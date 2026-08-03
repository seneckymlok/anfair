"""The Watch: a standing instruction that fires on events, not on the pool.

The distinction these tests pin is the whole design. A watch that re-selected
from the pool would grind through the same companies forever and bill for it;
one that selects only companies with a NEW award stays quiet on a quiet day,
and that quiet is correct.
"""

import os
from datetime import datetime, timedelta, timezone

import pytest

os.environ["ANFAIR_RUN_WORKER"] = "0"

from app import watches  # noqa: E402
from app.db import close_pool, get_pool  # noqa: E402

from test_orchestrate_e2e import EMAIL  # noqa: E402

ICO = "88000001"
NOTICE = "WATCH-TEST-0001"


async def _fixture(pool, *, award_days_ago: int):
    org_id = await pool.fetchval(
        """select om.org_id from organization_members om
           join auth.users u on u.id = om.user_id where u.email = $1""",
        EMAIL,
    )
    lens_id = await pool.fetchval(
        "select id from lenses where org_id is null and name = 'Web Rescue'"
    )
    await pool.execute("delete from watches where org_id = $1", org_id)
    await pool.execute(
        "delete from procurement_awards where notice_number = $1", NOTICE
    )
    company_id = await pool.fetchval(
        """insert into companies (country, ico, name, nace_code, source)
           values ('SK', $1, 'Watch Target s.r.o.', '99010', 'registeruz_ingest')
           on conflict (country, ico) do update set updated_at = now()
           returning id""",
        ICO,
    )
    await pool.execute("delete from leads where company_id = $1", company_id)
    await pool.execute(
        """insert into procurement_awards
             (notice_number, country, winner_ico, winner_name, buyer_name,
              title, amount, currency, publication_date, source_url)
           values ($1, 'SK', $2, 'Watch Target s.r.o.', 'Mesto Test',
                   'Testovacia zákazka', 50000, 'EUR',
                   current_date - $3::int, 'https://example.test/n')""",
        NOTICE, ICO, award_days_ago,
    )
    # Remembered, not clobbered: this org is shared with the billing tests,
    # and leaving a different balance behind makes them fail depending on the
    # order pytest happens to pick.
    previous = await pool.fetchval(
        "select balance_credits from internal_wallets where org_id = $1", org_id
    )
    await pool.execute(
        "update internal_wallets set balance_credits = 200 where org_id = $1",
        org_id,
    )
    return org_id, lens_id, company_id, previous


async def _make_watch(pool, org_id, lens_id, *, last_run_at, cap=5):
    return await pool.fetchval(
        """insert into watches
             (org_id, lens_id, prompt, criteria, max_leads_per_day, last_run_at)
           values ($1, $2, 'firmy s vyhratou zákazkou', $3, $4, $5)
           returning id""",
        # NACE 99 (extraterritorial bodies) is effectively absent from the real
        # pool, so a live award winner cannot wander into this assertion.
        org_id, lens_id, {"region": "SK", "nace_prefixes": ["99"]}, cap,
        last_run_at,
    )


async def _cleanup(pool, company_id, org_id=None, previous=None):
    await pool.execute("delete from leads where company_id = $1", company_id)
    if org_id is not None and previous is not None:
        await pool.execute(
            "update internal_wallets set balance_credits = $2 where org_id = $1",
            org_id, previous,
        )
    await pool.execute(
        "delete from procurement_awards where notice_number = $1", NOTICE
    )
    await pool.execute("delete from companies where ico = $1", ICO)


@pytest.mark.asyncio
async def test_a_new_award_triggers_the_watch():
    pool = await get_pool()
    org_id, lens_id, company_id, previous = await _fixture(pool, award_days_ago=1)
    watch_id = await _make_watch(
        pool, org_id, lens_id,
        last_run_at=datetime.now(timezone.utc) - timedelta(days=3),
    )
    watch = await pool.fetchrow("select * from watches where id = $1", watch_id)

    outcome = await watches.run_watch(watch)
    assert outcome["leads_created"] == 1

    lead = await pool.fetchrow(
        "select watch_id, status from leads where company_id = $1", company_id
    )
    # The lead knows which watch produced it, so the UI can say why it
    # appeared overnight.
    assert lead["watch_id"] == watch_id
    assert lead["status"] == "new"

    await _cleanup(pool, company_id, org_id, previous)
    await close_pool()


@pytest.mark.asyncio
async def test_an_award_outside_the_window_does_not_trigger():
    """The core of the design: a watch fires on what is recent, not on what
    exists. An old award is not a reason to write today."""
    pool = await get_pool()
    org_id, lens_id, company_id, previous = await _fixture(pool, award_days_ago=30)
    watch_id = await _make_watch(
        pool, org_id, lens_id,
        last_run_at=datetime.now(timezone.utc) - timedelta(days=1),
    )
    watch = await pool.fetchrow("select * from watches where id = $1", watch_id)

    outcome = await watches.run_watch(watch)
    assert outcome == {"candidates": 0}
    assert await pool.fetchval(
        "select count(*) from leads where company_id = $1", company_id
    ) == 0
    # A quiet run still moves the clock forward.
    assert await pool.fetchval(
        "select last_run_at from watches where id = $1", watch_id
    ) is not None

    await _cleanup(pool, company_id, org_id, previous)
    await close_pool()


@pytest.mark.asyncio
async def test_the_daily_cap_stops_unattended_spending():
    """A watch spends credits with nobody present, so the cap is the brake.
    Once spent it must still advance the clock, or tomorrow replays today."""
    pool = await get_pool()
    org_id, lens_id, company_id, previous = await _fixture(pool, award_days_ago=1)
    watch_id = await _make_watch(
        pool, org_id, lens_id,
        last_run_at=datetime.now(timezone.utc) - timedelta(days=3), cap=1,
    )
    watch = await pool.fetchrow("select * from watches where id = $1", watch_id)

    assert (await watches.run_watch(watch))["leads_created"] == 1

    # Second pass on the same day: the cap is spent.
    watch = await pool.fetchrow("select * from watches where id = $1", watch_id)
    assert await watches.run_watch(watch) == {"capped": True}
    assert await pool.fetchval(
        "select last_run_at from watches where id = $1", watch_id
    ) is not None

    await _cleanup(pool, company_id, org_id, previous)
    await close_pool()


@pytest.mark.asyncio
async def test_a_paused_watch_is_never_picked_up():
    """Asserted against the selection itself rather than by running a sweep.

    Calling the global sweep from a test would evaluate whatever real watches
    the database holds, spending credits and creating leads that other tests
    then count: it made the suite fail roughly one run in five, depending on
    the order pytest picked."""
    pool = await get_pool()
    org_id, lens_id, company_id, previous = await _fixture(pool, award_days_ago=1)
    watch_id = await _make_watch(
        pool, org_id, lens_id,
        last_run_at=datetime.now(timezone.utc) - timedelta(days=3),
    )

    async with pool.acquire() as conn:
        assert watch_id in [w["id"] for w in await watches._due_watches(conn)]

        await conn.execute(
            "update watches set status = 'paused' where id = $1", watch_id
        )
        assert watch_id not in [w["id"] for w in await watches._due_watches(conn)]

    await _cleanup(pool, company_id, org_id, previous)
    await close_pool()
