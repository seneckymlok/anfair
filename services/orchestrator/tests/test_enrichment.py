"""Background website discovery: priority, and what a null result means.

Two properties carry the whole design. The pass must reach tender winners
before micro-companies, because measured hit rates are 36% against ~0% and
working alphabetically would spend its day on companies with no web presence.
And "looked, found nothing" must be recorded as a finding, or selection keeps
offering the same company as a web-audit target forever.
"""

import os
from datetime import datetime, timezone

import pytest

os.environ["ANFAIR_RUN_WORKER"] = "0"

from app import enrichment  # noqa: E402
from app.db import close_pool, get_pool  # noqa: E402

WINNER, PLAIN = "97000001", "97000002"
NOTICE = "PREFETCH-TEST-1"


async def _fixture(pool, winner_statements: int = 99):
    await pool.execute(
        "delete from procurement_awards where notice_number = $1", NOTICE
    )
    await pool.execute(
        "delete from companies where ico in ($1, $2)", WINNER, PLAIN
    )
    # The fixtures have to sort ahead of a live pool, and the queue orders on
    # award, then two-or-more statements, then age. Age alone is not enough:
    # a real tender winner that also files statements outranks a fixture that
    # does not, which is exactly how these tests broke the day the award feed
    # was backfilled. So the winner carries all three by default and lands at
    # position one; the plain company carries statements and age but no award,
    # which puts it behind every award holder.
    #
    # `winner_statements=0` is for the one test that is actually about the
    # ranking rule -- award beating statements -- and that test compares the
    # two fixtures directly rather than reading a position out of a live
    # queue.
    #
    # Position matters because prefetch stamps website_checked_at on
    # everything it touches. This suite once ran with limit=3000 against the
    # real pool, marking three thousand companies as "checked, no website" on
    # the word of a stub that never fetched one -- and the queue selects
    # `where website_checked_at is null`, so each run made three thousand
    # companies permanently invisible to real discovery. 50 994 had
    # accumulated before it was caught.
    for ico, name, statements, born in (
        (WINNER, "Vitaz Tendra s.r.o.", winner_statements,
         datetime(2000, 1, 1, tzinfo=timezone.utc)),
        (PLAIN, "Bezny Podnik s.r.o.", 99,
         datetime(2000, 1, 2, tzinfo=timezone.utc)),
    ):
        await pool.execute(
            """insert into companies
                 (country, ico, name, nace_code, source, raw, created_at)
               values ('SK', $1, $2, '9820', 'registeruz_ingest',
                       jsonb_build_object('statement_count', $3::int),
                       $4)""",
            ico, name, statements, born,
        )
    await pool.execute(
        """insert into procurement_awards
             (notice_number, country, winner_ico, winner_name, publication_date,
              source_url)
           values ($1, 'SK', $2, 'Vitaz Tendra s.r.o.', current_date,
                   'https://example.test/n')""",
        NOTICE, WINNER,
    )


async def _cleanup(pool):
    await pool.execute(
        "delete from procurement_awards where notice_number = $1", NOTICE
    )
    await pool.execute(
        "delete from companies where ico in ($1, $2)", WINNER, PLAIN
    )


@pytest.mark.asyncio
async def test_tender_winners_are_checked_first():
    """The ranking rule, tested on the rule rather than on a queue position.

    An award outranks the statement tiebreaker: the winner here files nothing
    and the plain company files ninety-nine, and the winner still comes first.

    Asserted by running the queue's own ordering over just these two rows.
    Reading a position out of the live queue instead made this a function of
    what else the pool happened to contain -- it passed at 19k companies,
    broke at 60k, and broke again the day real tender winners were backfilled,
    having tested nothing about ordering on any of those runs. And it wrote to
    every company it passed on the way."""
    pool = await get_pool()
    await _fixture(pool, winner_statements=0)

    order = [
        r["ico"]
        for r in await pool.fetch(
            enrichment._CANDIDATES_SQL.replace(
                "where c.website_checked_at is null",
                "where c.ico = any($2) and c.website_checked_at is null",
            ),
            10,
            [WINNER, PLAIN],
        )
    ]
    assert order == [WINNER, PLAIN], (
        "the tender winner must outrank a company with more statements"
    )

    await _cleanup(pool)
    await close_pool()


@pytest.mark.asyncio
async def test_finding_nothing_is_recorded_as_a_finding(monkeypatch):
    """Otherwise the same company is re-checked forever and selection keeps
    offering it as a web-audit target."""
    pool = await get_pool()
    await _fixture(pool)

    async def nothing_found(params):
        return {"website_url": None, "verification": None, "candidates_checked": ["x.sk"]}

    monkeypatch.setattr(enrichment, "website_discovery", nothing_found)
    result = await enrichment.prefetch_websites(limit=1)
    assert result["found"] == 0

    row = await pool.fetchrow(
        "select website_url, website_checked_at from companies where ico = $1",
        WINNER,
    )
    assert row["website_url"] is None
    assert row["website_checked_at"] is not None

    # Checked companies drop out of the queue.
    assert await pool.fetchval(
        """select count(*) from companies
           where ico = $1 and website_checked_at is null""",
        WINNER,
    ) == 0

    await _cleanup(pool)
    await close_pool()


@pytest.mark.asyncio
async def test_an_unreachable_company_stays_unchecked(monkeypatch):
    """A crash is not evidence of absence: leaving the timestamp null is what
    lets a later pass try again."""
    pool = await get_pool()
    await _fixture(pool)

    async def boom(params):
        raise RuntimeError("dns exploded")

    monkeypatch.setattr(enrichment, "website_discovery", boom)
    assert (await enrichment.prefetch_websites(limit=1))["checked"] == 0
    assert await pool.fetchval(
        "select website_checked_at from companies where ico = $1", WINNER
    ) is None

    await _cleanup(pool)
    await close_pool()


@pytest.mark.asyncio
async def test_a_discovered_site_is_stored_with_its_verification(monkeypatch):
    pool = await get_pool()
    await _fixture(pool)

    async def found(params):
        return {
            "website_url": "https://vitaztendra.sk",
            "verification": "ico_match",
            "candidates_checked": ["vitaztendra.sk"],
        }

    monkeypatch.setattr(enrichment, "website_discovery", found)
    assert (await enrichment.prefetch_websites(limit=1))["found"] == 1

    row = await pool.fetchrow(
        "select website_url, website_verification from companies where ico = $1",
        WINNER,
    )
    assert row["website_url"] == "https://vitaztendra.sk"
    assert row["website_verification"] == "ico_match"

    await _cleanup(pool)
    await close_pool()
