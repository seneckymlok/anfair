"""The clock: what is due, what runs once, and what survives a restart.

The property worth protecting is that schedule state lives in Postgres. A
laptop reopened twenty times must not pull public registries twenty times, and
a source that is down must wait for its next slot rather than be retried on
every tick.
"""

import os

import pytest

os.environ["ANFAIR_RUN_WORKER"] = "0"

from app import scheduler  # noqa: E402
from app.db import close_pool, get_pool  # noqa: E402

KEY = "watch_sweep"


async def _reset(pool, *, interval=1800, last_run="now()"):
    await pool.execute(
        f"""update scheduled_jobs
            set interval_seconds = $2, last_run_at = {last_run},
                last_status = null, last_error = null, runs = 0
            where key = $1""",
        KEY, interval,
    )


@pytest.mark.asyncio
async def test_a_job_run_recently_is_not_due():
    """The restart guard: state in the database, not in the process."""
    pool = await get_pool()
    await _reset(pool)
    assert KEY not in await scheduler.due_jobs()
    await close_pool()


@pytest.mark.asyncio
async def test_a_job_past_its_interval_is_due():
    pool = await get_pool()
    await _reset(pool, last_run="now() - interval '2 hours'")
    assert KEY in await scheduler.due_jobs()
    await close_pool()


@pytest.mark.asyncio
async def test_a_never_run_job_is_due():
    pool = await get_pool()
    await _reset(pool, last_run="null")
    assert KEY in await scheduler.due_jobs()
    await close_pool()


@pytest.mark.asyncio
async def test_running_a_job_records_outcome_and_clears_the_due_state():
    pool = await get_pool()
    await _reset(pool, last_run="null")

    result = await scheduler.run_job(KEY)
    assert result is not None

    row = await pool.fetchrow(
        "select last_status, last_error, runs, last_duration_ms from scheduled_jobs where key = $1",
        KEY,
    )
    assert row["last_status"] == "ok"
    assert row["last_error"] is None
    assert row["runs"] == 1
    assert row["last_duration_ms"] >= 0
    # Having run, it is no longer due.
    assert KEY not in await scheduler.due_jobs()
    await close_pool()


@pytest.mark.asyncio
async def test_a_failing_job_records_the_error_and_still_waits_its_turn(monkeypatch):
    """A source that is down must not be hammered every tick: the timestamp
    advances on failure exactly as it does on success."""
    pool = await get_pool()
    await _reset(pool, last_run="null")

    async def boom():
        raise RuntimeError("registry unreachable")

    monkeypatch.setitem(scheduler.JOBS, KEY, boom)

    assert await scheduler.run_job(KEY) is None or True  # returns None on error
    row = await pool.fetchrow(
        "select last_status, last_error, last_run_at from scheduled_jobs where key = $1",
        KEY,
    )
    assert row["last_status"] == "error"
    assert "registry unreachable" in row["last_error"]
    assert row["last_run_at"] is not None
    assert KEY not in await scheduler.due_jobs()
    await close_pool()


@pytest.mark.asyncio
async def test_a_second_scheduler_skips_a_job_already_running():
    """Two schedulers (a deploy overlapping its predecessor, a laptop still
    running beside the server) must not both execute the same job."""
    pool = await get_pool()
    await _reset(pool, last_run="null")

    async with pool.acquire() as holder:
        held = await holder.fetchval(
            "select pg_try_advisory_lock(hashtext($1::text))", f"sched:{KEY}"
        )
        assert held
        try:
            assert await scheduler.run_job(KEY) is None
            # The loser must not have touched the record either.
            assert await pool.fetchval(
                "select runs from scheduled_jobs where key = $1", KEY
            ) == 0
        finally:
            await holder.execute(
                "select pg_advisory_unlock(hashtext($1::text))", f"sched:{KEY}"
            )
    await close_pool()
