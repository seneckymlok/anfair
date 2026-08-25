"""The clock. Runs the standing work nobody is present to trigger.

Six jobs, each with its own cadence: pull the day's contract awards, widen
the company pool, walk the historical backlog behind it, look up websites for
companies nobody has asked about yet, grade those websites so selection can
rank on evidence instead of guessing, and sweep every active watch for
companies that just became worth writing to.

Two properties matter more than the loop itself.

Schedule state lives in Postgres, not in memory, so a process that restarts
twenty times does not pull TED twenty times. `last_run_at` is what makes a job
due, and it is written whether the run succeeded or failed: a source that is
down should be retried on the next tick, not hammered in a tight loop.

Every run takes a session-level advisory lock on its key, so two schedulers
(a deploy overlapping its predecessor, a laptop still running alongside the
server) cannot execute the same job at the same time. The loser skips rather
than waits, because the work is already being done.

Run:  ./.venv/bin/python -m app.scheduler      (standalone)
      ANFAIR_RUN_SCHEDULER=1 with the API      (in-process, local development)
"""

import asyncio
import logging
import time

from . import (
    contacts,
    domains,
    enrichment,
    prequalify,
    procurement,
    revenue,
    sourcing,
    vitality,
    watches,
)
from .db import close_pool, get_pool

log = logging.getLogger("anfair.scheduler")

TICK_SECONDS = 60
# How many registry units one growth pass walks. Measured at ~36 units a
# second, so this is roughly 90 seconds of work and yields ~700 companies.
# Paired with the three-hour cadence in 0027 that is ~5 000 companies a day,
# which walks the whole 2024-onward band in about a month.
POOL_GROWTH_UNITS = 3000
# The backfill lane's slice per tick. 0035 removed the unit-id floor that was
# discarding ~250k pre-2010 companies, leaving a 0 -> 2 607 441 backlog.
#
# 8 000 was chosen to spread the sweep over several nights, on an estimate of
# 4-8h for the whole thing. Measured against the live register it is 69 ids/s
# sustained, so 8 000 a tick is about two minutes of work an hour and the
# backlog needs eleven days. That is too slow to be useful and it is not
# buying the register much: the total number of requests is the same either
# way, only spread thinner.
#
# 150 000 is about 36 minutes at the measured rate. The ceiling is what the
# rest of the tick can spare rather than what the register can take: jobs run
# sequentially in one loop, so a slice long enough to fill the hour would
# starve contact_prefetch and vitality_check, which are the passes that make
# the queue usable. This leaves them roughly twenty minutes an hour, which is
# far more than the few they need.
#
# Overlap is not a risk. Every run holds an advisory lock on its key, so a
# slice that overruns simply makes the next tick skip, and the cursor is
# committed page by page so nothing is re-walked.
POOL_BACKFILL_UNITS = 150000
# How far back the award feed re-reads on every pull.
#
# Seven days was too narrow, and the gap it left was silent. Production went
# from 2026-08-11 to 2026-08-21 with no awards at all while TED held 101 for
# those dates: notices reach the API days after their publication date, so a
# window that only just covers the interval between runs keeps missing the
# ones that arrived late -- and once a day falls outside the window it is
# never looked at again.
#
# Thirty days is now genuinely cheap, because procurement.ingest skips notices
# it has already stored instead of re-fetching the whole window. The catch-up
# run that found this read 213 notices to store 21; the same run today reads
# only what is new.
TED_WINDOW_DAYS = 30
# Companies whose website is looked up per background pass. Measured at ~58 a
# minute, so this is about four minutes of work — short enough not to hold up
# the watch sweep, which runs from the same tick.
WEBSITE_PREFETCH_BATCH = 250
# Companies graded per pass. One HTTP request each at eight concurrent, so this
# is a couple of minutes of work; it feeds on what website_prefetch discovers,
# so a larger batch would outrun its own supply of newly-found sites.
POOL_PREQUALIFY_BATCH = 200


async def _ted_ingest() -> dict:
    """Pull the awards, then give the new winners an industry.

    The two belong in one job: without the second step a watch filtered by
    industry matches nothing, because TED names the winner but never its
    trade."""
    ingested = await procurement.ingest(days_back=TED_WINDOW_DAYS)
    enriched = await procurement.enrich_missing_nace()
    return {**ingested, "nace_filled": enriched["filled"]}


async def _pool_growth() -> dict:
    """Freshness: units the register has changed since this lane last ran."""
    return await sourcing.ingest(unit_count=POOL_GROWTH_UNITS, lane="recent")


async def _pool_backfill() -> dict:
    """Depth: the historical backlog, once, then idle forever."""
    return await sourcing.ingest(unit_count=POOL_BACKFILL_UNITS, lane="backfill")


async def _domain_index_refresh() -> dict:
    """The .sk domain file, folded into the index it backs."""
    return await domains.refresh_index()


async def _domain_match() -> dict:
    """Offer the index to companies that still have no website.

    Runs hourly against a daily file on purpose: the input that changes is the
    pool, not the file. The backfill adds companies continuously and each new
    batch has never been shown the index."""
    return await domains.match_pool()


async def _domain_verify() -> dict:
    """Prove or drop what the index proposed.

    Separate from the match job because it is the only part of the index that
    costs HTTP -- one fetch per candidate -- so it is paced like the other
    fetching passes rather than like the free lookup."""
    return await domains.verify_candidates()


async def _contact_prefetch() -> dict:
    """Read company sites for an email or phone, ahead of anybody needing one.

    Paced like website_prefetch rather than like the free index passes: this
    one fetches two or three pages per company against a different host each
    time, so the batch is politeness to many small sites rather than
    throughput against one."""
    return await contacts.prefetch_contacts()


async def _vitality_check() -> dict:
    """Read filing history, so the queue can tell trading from dormant.

    Only for companies that can actually be rung: knowing a company with no
    phone number stopped filing in 2014 changes nothing anybody does."""
    return await vitality.check_vitality()


async def _financial_growth_check() -> dict:
    """Read revenue growth, so the call dossier can show tržby before a lead
    exists -- the one thing knižnica had that the call queue did not."""
    return await revenue.check_revenue()


async def _call_score_refresh() -> dict:
    """Recompute the queue's ranking.

    Hourly rather than at hand-out time: somebody works this queue forty times
    an hour and waits for each card, while the inputs change a few times a day
    when a contact is discovered or a site is graded."""
    pool = await get_pool()
    changed = await pool.fetchval("select refresh_call_scores()")
    return {"rescored": changed}


async def _watch_sweep() -> dict:
    return await watches.sweep()


async def _website_prefetch() -> dict:
    return await enrichment.prefetch_websites(WEBSITE_PREFETCH_BATCH)


async def _pool_prequalify() -> dict:
    return await prequalify.prequalify(POOL_PREQUALIFY_BATCH)


JOBS = {
    "ted_ingest_sk": _ted_ingest,
    "pool_growth": _pool_growth,
    "pool_backfill": _pool_backfill,
    "domain_index_refresh": _domain_index_refresh,
    "domain_match": _domain_match,
    "domain_verify": _domain_verify,
    "contact_prefetch": _contact_prefetch,
    "vitality_check": _vitality_check,
    "call_score_refresh": _call_score_refresh,
    "financial_growth_check": _financial_growth_check,
    "watch_sweep": _watch_sweep,
    "website_prefetch": _website_prefetch,
    "pool_prequalify": _pool_prequalify,
}


async def due_jobs() -> list[str]:
    pool = await get_pool()
    rows = await pool.fetch(
        """select key from scheduled_jobs
           where last_run_at is null
              or last_run_at < now() - make_interval(secs => interval_seconds)
           order by last_run_at nulls first"""
    )
    return [r["key"] for r in rows if r["key"] in JOBS]


async def run_job(key: str) -> dict | None:
    """Execute one scheduled job under its advisory lock. Returns None when
    another process holds the lock."""
    pool = await get_pool()
    async with pool.acquire() as conn:
        locked = await conn.fetchval(
            "select pg_try_advisory_lock(hashtext($1::text))", f"sched:{key}"
        )
        if not locked:
            log.info("scheduled job %s already running elsewhere; skipping", key)
            return None
        started = time.monotonic()
        try:
            result = await JOBS[key]()
            status, error = "ok", None
            log.info("scheduled job %s: %s", key, result)
        except Exception as exc:
            result, status = None, "error"
            error = f"{type(exc).__name__}: {exc}"[:1000]
            log.exception("scheduled job %s failed", key)
        finally:
            # Recorded even on failure: a source that is down must wait for
            # its next slot rather than be retried every tick.
            await conn.execute(
                """update scheduled_jobs
                   set last_run_at = now(), last_status = $2, last_error = $3,
                       last_duration_ms = $4, runs = runs + 1, updated_at = now()
                   where key = $1""",
                key, status, error,
                int((time.monotonic() - started) * 1000),
            )
            await conn.execute(
                "select pg_advisory_unlock(hashtext($1::text))", f"sched:{key}"
            )
        return result


async def tick() -> int:
    """One pass over the schedule. Returns how many jobs ran."""
    ran = 0
    for key in await due_jobs():
        if await run_job(key) is not None:
            ran += 1
    return ran


async def run_forever() -> None:
    log.info("scheduler started (tick every %ds)", TICK_SECONDS)
    while True:
        try:
            await tick()
        except Exception:
            log.exception("scheduler tick failed; continuing")
        await asyncio.sleep(TICK_SECONDS)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)

    async def main():
        try:
            await run_forever()
        finally:
            await close_pool()

    asyncio.run(main())
