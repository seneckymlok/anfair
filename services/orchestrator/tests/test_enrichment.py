"""Background website discovery: priority, and what a null result means.

Two properties carry the whole design. The pass must reach tender winners
before micro-companies, because measured hit rates are 36% against ~0% and
working alphabetically would spend its day on companies with no web presence.
And "looked, found nothing" must be recorded as a finding, or selection keeps
offering the same company as a web-audit target forever.
"""

import os

import pytest

os.environ["ANFAIR_RUN_WORKER"] = "0"

from app import enrichment  # noqa: E402
from app.db import close_pool, get_pool  # noqa: E402

WINNER, PLAIN = "97000001", "97000002"
NOTICE = "PREFETCH-TEST-1"


async def _fixture(pool):
    await pool.execute(
        "delete from procurement_awards where notice_number = $1", NOTICE
    )
    await pool.execute(
        "delete from companies where ico in ($1, $2)", WINNER, PLAIN
    )
    # The winner carries no statements and the plain company carries many:
    # if the award really outranks everything else, the winner still comes
    # first.
    #
    # created_at in 2000 puts both at the head of their group -- the winner
    # first overall, the plain company first among the rest -- so a limit of
    # two reaches them -- and only them, so the pass touches no real company
    # at all. That matters far more than it looks: prefetch stamps
    # website_checked_at on everything it touches, and this suite ran against
    # the real pool with limit=3000. Every run marked three thousand real
    # companies as "checked, no website" using a stub that never looked at
    # one, and the enrichment queue selects `where website_checked_at is
    # null` -- so each run made three thousand companies permanently
    # invisible to real website discovery. 50 994 of them had accumulated
    # before this was caught.
    for ico, name, statements in (
        (WINNER, "Vitaz Tendra s.r.o.", 0),
        (PLAIN, "Bezny Podnik s.r.o.", 99),
    ):
        await pool.execute(
            """insert into companies
                 (country, ico, name, nace_code, source, raw, created_at)
               values ('SK', $1, $2, '9820', 'registeruz_ingest',
                       jsonb_build_object('statement_count', $3::int),
                       timestamptz '2000-01-01')""",
            ico, name, statements,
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
async def test_tender_winners_are_checked_first(monkeypatch):
    pool = await get_pool()
    await _fixture(pool)

    order: list[str] = []

    async def fake_discovery(params):
        order.append(params["ico"])
        # The caller must be running without the model; spending the daily
        # quota on companies nobody asked about is the failure this avoids.
        assert params["use_llm"] is False
        return {"website_url": None, "verification": None, "candidates_checked": []}

    monkeypatch.setattr(enrichment, "website_discovery", fake_discovery)

    # Relative order, not absolute position: the pool holds real companies
    # and this test is about the ranking rule, not about being alone in it.
    #
    # Which also means the batch cannot be assumed to reach both fixtures. The
    # pool is now hundreds of thousands of companies deep, so a company with
    # no award may simply sit past the limit -- and that is the ranking rule
    # succeeding, not failing. Asserting `index(PLAIN)` outright made this
    # test a function of pool size: it passed at 19k companies and broke at
    # 60k, having tested nothing about ordering either time.
    await enrichment.prefetch_websites(limit=2)
    assert WINNER in order, "the tender winner must be reached at all"
    assert PLAIN not in order or order.index(WINNER) < order.index(PLAIN), (
        "the tender winner must be reached before a company with no award"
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
    result = await enrichment.prefetch_websites(limit=2)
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
    assert (await enrichment.prefetch_websites(limit=2))["checked"] == 0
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
