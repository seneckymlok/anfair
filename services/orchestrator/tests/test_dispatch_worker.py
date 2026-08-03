"""The dispatch -> worker -> billing -> scoring flow, without the network.

test_orchestrate_e2e.py verifies the same path against real registries and
real websites, which is what proves the scrapers actually work; it is marked
`live` because a ministry's slow minute must never fail this suite. This test
covers everything around the scrapers by substituting them: that a job is
charged before it runs, that a failed job refunds exactly its own credit, that
schema-invalid output is rejected as a failure, and that scoring runs from
whatever succeeded.
"""

import os

import httpx
import pytest

os.environ["ANFAIR_RUN_WORKER"] = "0"

from app import main as app_main  # noqa: E402
from app.agent import LensRequest  # noqa: E402
from app.db import close_pool, get_pool  # noqa: E402
from app.scrapers import SCRAPERS  # noqa: E402
from app.worker import poll_once  # noqa: E402

from test_orchestrate_e2e import EMAIL, _sign_in  # noqa: E402

TARGET = {
    "country": "SK",
    "ico": "70000001",
    "name": "Stub Company s.r.o.",
    "url": "https://stub.example.sk",
}

# Chosen so exactly two of the three signals pass: ad_spend (35) and
# tech_failure (25, lighthouse below 50), while financial_growth fails
# because its scraper errors. 60 is under the lens threshold of 70, so the
# test also pins that a good-but-not-flagged lead stays unflagged.
STUB_RESULTS = {
    "registry_lookup": {
        "legal_form": "Spoločnosť s ručením obmedzeným",
        "active": True,
        "nace_code": "6201",
        "established_on": "2019-04-01",
    },
    "ad_pixel_detect": {
        "ad_platforms_detected": ["google_ads", "meta"],
        "google_ads_conversion_id": "AW-11406868611",
        "meta_pixel_id": "1234567890123456",
    },
    "tech_failure_grade": {
        "mobile_lighthouse_score": 34,
        "https_enabled": True,
        "footer_copyright_year": None,
        "tech_stack": ["WordPress 6.7.5"],
    },
}


class _StubFailure(Exception):
    pass


async def _reset_org(pool, org_id):
    """Both tests reuse one org and one stub company, so each must start from
    a known-empty book: a leftover succeeded job from the previous test is
    indistinguishable from this test's own result when querying by org."""
    await pool.execute("delete from leads where org_id = $1", org_id)
    await pool.execute("delete from companies where ico = $1", TARGET["ico"])
    await pool.execute(
        "update internal_wallets set balance_credits = 100 where org_id = $1", org_id
    )


def _install_stubs(monkeypatch, *, failing: str = "financial_growth"):
    """Replace scraper callables in the shared registry dict, which both the
    dispatcher and the worker read, so both see the same set."""
    for key in list(SCRAPERS):
        if key == failing:
            async def fail(params, _key=key):
                raise _StubFailure(f"stubbed failure for {_key}")

            monkeypatch.setitem(SCRAPERS, key, fail)
        elif key in STUB_RESULTS:
            async def ok(params, _key=key):
                return STUB_RESULTS[_key]

            monkeypatch.setitem(SCRAPERS, key, ok)


@pytest.mark.asyncio
async def test_dispatch_worker_billing_and_scoring(monkeypatch):
    async def fake_resolve(prompt: str) -> LensRequest:
        return LensRequest(
            persona="performance_marketer",
            region="SK",
            industry_keywords=["stub"],
            required_signals=["financial_growth", "ad_spend", "tech_failure"],
            nace_prefixes=[],
            target_count=1,
        )

    monkeypatch.setattr(app_main, "resolve_lens_request", fake_resolve)
    _install_stubs(monkeypatch)

    token = await _sign_in()
    pool = await get_pool()
    org_id = await pool.fetchval(
        """select om.org_id from organization_members om
           join auth.users u on u.id = om.user_id where u.email = $1""",
        EMAIL,
    )
    await _reset_org(pool, org_id)
    start_balance = 100

    transport = httpx.ASGITransport(app=app_main.app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post(
            "/orchestrate",
            headers={"Authorization": f"Bearer {token}"},
            json={"prompt": "stubbed hunt", "targets": [TARGET]},
            timeout=30,
        )
    assert resp.status_code == 200, resp.text
    body = resp.json()

    # A pasted target carries its own url, so website_discovery is not needed
    # and the other four scrapers all enqueue.
    assert body["jobs_enqueued"] == {
        "registry_lookup": 1,
        "financial_growth": 1,
        "ad_pixel_detect": 1,
        "tech_failure_grade": 1,
        "contact_discovery": 1,
    }
    # parse(1) + registry(1) + financial(3) + pixel(2) + tech(5)
    # + contacts(2) = 14
    assert body["credit_balance"] == start_balance - 14

    for _ in range(10):
        if await poll_once() == 0:
            pending = await pool.fetchval(
                """select count(*) from scrape_jobs
                   where status in ('queued','running') and org_id = $1""",
                org_id,
            )
            if pending == 0:
                break

    jobs = {
        row["scraper_key"]: row
        for row in await pool.fetch(
            """select scraper_key, status, result, error from scrape_jobs
               where org_id = $1""",
            org_id,
        )
    }
    assert jobs["registry_lookup"]["status"] == "succeeded"
    assert jobs["ad_pixel_detect"]["status"] == "succeeded"
    assert jobs["tech_failure_grade"]["status"] == "succeeded"

    failed = jobs["financial_growth"]
    assert failed["status"] == "failed"
    assert "_StubFailure" in failed["error"]

    # Only the failed job's own credit comes back: 12 spent, 3 refunded.
    assert await pool.fetchval(
        "select balance_credits from internal_wallets where org_id = $1", org_id
    ) == start_balance - 14 + 3

    lead = await pool.fetchrow(
        "select priority_score, priority_flag, signals from leads where org_id = $1",
        org_id,
    )
    assert lead["signals"] == {
        "financial_growth": False,
        "ad_spend": True,
        "tech_failure": True,
        # No public contract for this stub company, and absence of a signal is
        # never evidence: it simply does not score.
        "recent_award": False,
    }
    # ad_spend (25) + tech_failure (20) under the weights that make room for
    # the timing signal; still short of the lens threshold of 70.
    assert lead["priority_score"] == 45
    assert lead["priority_flag"] is None  # threshold is 70

    await pool.execute("delete from companies where ico = $1", TARGET["ico"])
    await close_pool()


@pytest.mark.asyncio
async def test_schema_invalid_scraper_output_fails_and_refunds(monkeypatch):
    """The worker validates every result against scraper_registry.output_schema.
    A scraper that returns the wrong shape must fail the job and refund it,
    exactly like an exception would: the user never pays for unusable output."""

    async def fake_resolve(prompt: str) -> LensRequest:
        return LensRequest(
            persona="performance_marketer", region="SK",
            industry_keywords=["stub"], required_signals=["ad_spend"],
            nace_prefixes=[], target_count=1,
        )

    monkeypatch.setattr(app_main, "resolve_lens_request", fake_resolve)
    _install_stubs(monkeypatch)

    async def wrong_shape(params):
        # ad_platforms_detected is required and must be an array.
        return {"ad_platforms_detected": "google_ads"}

    monkeypatch.setitem(SCRAPERS, "ad_pixel_detect", wrong_shape)

    token = await _sign_in()
    pool = await get_pool()
    org_id = await pool.fetchval(
        """select om.org_id from organization_members om
           join auth.users u on u.id = om.user_id where u.email = $1""",
        EMAIL,
    )
    await _reset_org(pool, org_id)

    transport = httpx.ASGITransport(app=app_main.app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post(
            "/orchestrate",
            headers={"Authorization": f"Bearer {token}"},
            json={"prompt": "stubbed hunt", "targets": [TARGET]},
            timeout=30,
        )
    assert resp.status_code == 200, resp.text

    for _ in range(10):
        if await poll_once() == 0:
            break

    job = await pool.fetchrow(
        """select status, error from scrape_jobs
           where org_id = $1 and scraper_key = 'ad_pixel_detect'""",
        org_id,
    )
    assert job["status"] == "failed"
    assert "schema validation" in job["error"]

    balance = await pool.fetchval(
        "select balance_credits from internal_wallets where org_id = $1", org_id
    )
    # 14 spent; the failed pixel job (2) and the stubbed financial failure
    # (3) both refund.
    assert balance == 100 - 14 + 2 + 3

    await pool.execute("delete from companies where ico = $1", TARGET["ico"])
    await close_pool()


@pytest.mark.asyncio
async def test_stale_running_jobs_are_requeued():
    """A worker that dies mid-job leaves the row claimed forever, and the user
    watches a spinner that can never resolve. Anything running past the bound
    is adopted back into the queue."""
    from app import worker

    pool = await get_pool()
    org_id = await pool.fetchval(
        """select om.org_id from organization_members om
           join auth.users u on u.id = om.user_id where u.email = $1""",
        EMAIL,
    )
    await _reset_org(pool, org_id)
    company_id = await pool.fetchval(
        """insert into companies (country, ico, name, source)
           values ('SK', $1, 'Stale Co s.r.o.', 'test') returning id""",
        TARGET["ico"],
    )
    lens_id = await pool.fetchval(
        "select id from lenses where org_id is null limit 1"
    )
    lead_id = await pool.fetchval(
        """insert into leads (org_id, company_id, lens_id, status)
           values ($1, $2, $3, 'new') returning id""",
        org_id, company_id, lens_id,
    )

    # One of each, claimed long enough ago to be presumed orphaned.
    scrape_id = await pool.fetchval(
        """insert into scrape_jobs
             (org_id, lead_id, scraper_key, params, status, started_at)
           values ($1, $2, 'registry_lookup', '{}'::jsonb, 'running',
                   now() - interval '30 minutes')
           returning id""",
        org_id, lead_id,
    )
    draft_id = await pool.fetchval(
        """insert into draft_jobs (org_id, lead_id, status, started_at)
           values ($1, $2, 'running', now() - interval '30 minutes')
           returning id""",
        org_id, lead_id,
    )
    # A job claimed just now must be left alone.
    fresh_id = await pool.fetchval(
        """insert into scrape_jobs
             (org_id, lead_id, scraper_key, params, status, started_at)
           values ($1, $2, 'financial_growth', '{}'::jsonb, 'running', now())
           returning id""",
        org_id, lead_id,
    )

    # Scoped to these rows on purpose: the global count is whatever other
    # tests happen to have left behind, and asserting on it makes this test
    # fail depending on execution order.
    await worker.recover_stale_jobs()

    assert await pool.fetchval(
        "select status from scrape_jobs where id = $1", scrape_id
    ) == "queued"
    assert await pool.fetchval(
        "select status from draft_jobs where id = $1", draft_id
    ) == "queued"
    assert await pool.fetchval(
        "select status from scrape_jobs where id = $1", fresh_id
    ) == "running"

    await pool.execute("delete from leads where id = $1", lead_id)
    await pool.execute("delete from companies where ico = $1", TARGET["ico"])
    await close_pool()


@pytest.mark.asyncio
async def test_pool_size_is_reported_so_thin_results_can_say_so():
    """A hunt for realitné agentúry once returned three property landlords,
    because the pool held exactly three companies in the whole sector and the
    query dutifully handed over all of them. "Here are your three" and "these
    three are everything I have" look identical in a list, so the count of
    what actually matched travels with the answer."""
    from app.dispatch import count_matching

    pool = await get_pool()
    org_id = await pool.fetchval(
        """select om.org_id from organization_members om
           join auth.users u on u.id = om.user_id where u.email = $1""",
        EMAIL,
    )
    await _reset_org(pool, org_id)

    # NACE 98 (self-subsistence households) is absent from the real pool, so
    # the fixtures below are the entire haystack for this query.
    for ico, name in [("98000001", "Alfa s.r.o."), ("98000002", "Beta s.r.o.")]:
        await pool.execute(
            """insert into companies (country, ico, name, nace_code, source)
               values ('SK', $1, $2, '9810', 'registeruz_ingest')
               on conflict (country, ico) do update set nace_code = '9810'""",
            ico, name,
        )

    assert await count_matching(pool, org_id, "SK", ["9810"]) == 2
    # A prefix nothing carries must report an empty haystack, not a guess.
    assert await count_matching(pool, org_id, "SK", ["9899"]) == 0

    await pool.execute(
        "delete from companies where ico in ('98000001', '98000002')"
    )
    await close_pool()
