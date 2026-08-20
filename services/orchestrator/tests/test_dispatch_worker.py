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


async def _async(value):
    """Lets a stub be written as a lambda returning a coroutine."""
    return value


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

    # A pasted target carries its own url, so website_discovery is not needed.
    # contact_discovery is absent because nothing is scored from it: it is
    # deferred until the lead actually qualifies (dispatch.DEFERRED_UNTIL_
    # QUALIFIED), so an unqualified lead never pays for an address nobody will
    # write to. It is reported as skipped rather than silently dropped.
    assert body["jobs_enqueued"] == {
        "registry_lookup": 1,
        "financial_growth": 1,
        "ad_pixel_detect": 1,
        "tech_failure_grade": 1,
    }
    assert body["jobs_skipped"]["contact_discovery"] == (
        "runs once the lead qualifies"
    )
    # parse(1) + registry(1) + financial(3) + pixel(2) + tech(5) = 12
    assert body["credit_balance"] == start_balance - 12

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
    ) == start_balance - 12 + 3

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
        # The stub tech_failure_grade result carries no accessibility_score
        # (0032 added the evaluator; STUB_RESULTS predates it), so it reads as
        # no evidence rather than a pass.
        "ux_failure": False,
    }
    # ad_spend (30, strong) + tech_failure (10, supporting) = 40 against the
    # bar of 60. One strong signal plus a supporting one is exactly the case
    # 0030's calibration refuses to call qualified, and this lead having no
    # contact_discovery job is the other half of that: it never qualified, so
    # the deferred enrichment never ran.
    assert lead["priority_score"] == 40
    assert lead["priority_flag"] is None  # threshold is 60
    assert "contact_discovery" not in jobs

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
    # 12 spent (contact_discovery is deferred until the lead qualifies, and
    # this one never does); the failed pixel job (2) and the stubbed financial
    # failure (3) both refund.
    assert balance == 100 - 12 + 2 + 3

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


# Passes both strong signals for the performance_marketer lens: ad_spend (30)
# from the stub pixel result above, plus financial_growth (30) from this. 60 is
# exactly the bar, which is the case worth pinning — the calibration in 0030
# promises that two strong signals qualify, so the boundary must qualify.
QUALIFYING_FINANCIALS = {
    "revenue_previous_year": 400000,
    "revenue_current_year": 500000,
    "revenue_growth_pct": 25.0,
    # Scoring requires the period to end inside the freshness window; a filer
    # whose newest statement is a decade old is not "growing".
    "period": "2025-01..2025-12",
}

# A site with nothing wrong with it, so tech_failure does NOT pass and the
# score lands on exactly 60 — two strong signals and nothing else. The default
# stub above has a failing Lighthouse, which would push this to 70 and stop the
# test from pinning the boundary the calibration actually promises.
HEALTHY_SITE = {
    "mobile_lighthouse_score": 95,
    "https_enabled": True,
    "footer_copyright_year": None,
    "tech_stack": [],
}

STUB_CONTACTS = {
    "emails": [{"value": "info@stub.example.sk", "confidence": "high"}],
    "phones": [],
    "pages_checked": ["https://stub.example.sk"],
}


@pytest.mark.asyncio
async def test_contact_discovery_runs_only_once_a_lead_qualifies(monkeypatch):
    """The deferred-enrichment contract, both halves.

    A lead that clears its lens threshold gets contact_discovery enqueued and
    charged after scoring — it is a lead we intend to write to, so it needs an
    address. And it gets exactly one: finishing that job settles the lead,
    which scores it again, which arrives back at the same enqueue point with
    the same flag still set, so without the "already has one?" guard this would
    bill an address every two seconds forever.
    """
    async def fake_resolve(prompt: str) -> LensRequest:
        return LensRequest(
            persona="performance_marketer",
            region="SK",
            industry_keywords=["stub"],
            required_signals=["financial_growth", "ad_spend"],
            nace_prefixes=[],
            target_count=1,
        )

    monkeypatch.setattr(app_main, "resolve_lens_request", fake_resolve)
    # Nothing fails here: financial_growth must succeed for the lead to reach
    # the bar, so `failing` is set to a key this lens does not use.
    _install_stubs(monkeypatch, failing="__none__")
    monkeypatch.setitem(
        SCRAPERS, "financial_growth", lambda params: _async(QUALIFYING_FINANCIALS)
    )
    monkeypatch.setitem(
        SCRAPERS, "contact_discovery", lambda params: _async(STUB_CONTACTS)
    )
    monkeypatch.setitem(
        SCRAPERS, "tech_failure_grade", lambda params: _async(HEALTHY_SITE)
    )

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
    assert "contact_discovery" not in resp.json()["jobs_enqueued"]

    # Drain: research settles, scoring flags the lead, the deferred job appears
    # and is itself claimed on a later pass.
    for _ in range(15):
        await poll_once()
        pending = await pool.fetchval(
            """select count(*) from scrape_jobs
               where status in ('queued','running') and org_id = $1""",
            org_id,
        )
        if pending == 0:
            break

    lead = await pool.fetchrow(
        "select id, priority_score, priority_flag from leads where org_id = $1",
        org_id,
    )
    # Exactly the bar: ad_spend (30) + financial_growth (30), tech_failure not
    # passing. "Two strong signals qualify" has to include the boundary or it
    # is not the rule it claims to be.
    assert lead["priority_score"] == 60
    assert lead["priority_flag"] == "HIGH_PRIORITY_WASTE"

    contact_jobs = await pool.fetch(
        """select status from scrape_jobs
           where lead_id = $1 and scraper_key = 'contact_discovery'""",
        lead["id"],
    )
    assert len(contact_jobs) == 1, "qualification must enqueue exactly one"
    assert contact_jobs[0]["status"] == "succeeded"

    # The address landed on the shared company row, not the lead.
    assert await pool.fetchval(
        """select count(*) from contacts c
           join leads l on l.company_id = c.company_id
           where l.id = $1 and c.kind = 'email'""",
        lead["id"],
    ) == 1

    # Re-entry guard: scoring the settled lead again must not queue a second.
    from app.worker import _enqueue_post_qualification

    await _enqueue_post_qualification({"lead_id": lead["id"], "org_id": org_id})
    assert await pool.fetchval(
        """select count(*) from scrape_jobs
           where lead_id = $1 and scraper_key = 'contact_discovery'""",
        lead["id"],
    ) == 1

    await pool.execute("delete from companies where ico = $1", TARGET["ico"])
    await close_pool()
