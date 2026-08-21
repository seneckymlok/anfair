"""Shared test hygiene.

The e2e tests seed fixture companies (IČO 600000xx) into the shared companies
pool with source='registeruz_ingest' because the auto-selection SQL requires
that source. Without cleanup they leak into the dev pool and show up in real
hunts against real registries, which report — correctly — that they do not
exist. The autouse teardown below removes them after every test session exit,
regardless of pass/fail.
"""

import asyncio

import pytest
import pytest_asyncio


@pytest_asyncio.fixture(autouse=True)
async def _fresh_pool_per_test():
    """pytest-asyncio gives every test its own event loop, but app.db caches
    one asyncpg pool at module level. A pool created in test A's loop poisons
    test B ("attached to a different loop" / "Event loop is closed") whenever
    any test skips its close_pool. Closing after every test, inside the test's
    own loop, makes each test build a fresh pool. close_pool is idempotent."""
    yield
    from app.db import close_pool

    await close_pool()


@pytest.fixture(autouse=True, scope="session")
def _purge_fixture_companies():
    """Purge before AND after the session.

    Teardown alone is not enough: an interrupted run leaves fixture companies
    behind, and with them the leads the e2e test created for them. The next
    run then finds its own candidates already taken and selects fewer than it
    asserts — a 1-in-3 flake that looks like a selection bug. Deleting the
    companies cascades to those leads, so purging first makes every run start
    from the same state regardless of how the last one ended."""
    _purge()
    yield
    _purge()


def _purge() -> None:
    from app.db import get_pool, close_pool

    async def run():
        pool = await get_pool()
        # '600000%', not '6000000%': the narrower pattern left the whole
        # 6000009x band unpurged, so a city-targeting test that failed
        # mid-run leaked Bratislava fixtures into the shared pool -- where
        # the next run's city counts would quietly include them.
        await pool.execute("delete from companies where ico like '600000%'")
        await close_pool()

    asyncio.run(run())
