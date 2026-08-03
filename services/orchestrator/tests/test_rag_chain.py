"""RAG chain tests: real DB, real routes, real JWT — only the two Anthropic
calls are stubbed (no key is configured in this environment; the live pass is
a separate step once ANTHROPIC_API_KEY exists).

Covers: Step A fact assembly from actual job rows, the validate-retry-fallback
loop with its DB writes, needs_manual_review, and the route's full billing
contract (402 at zero balance, 503 + refund without a key, 404 cross-org).
"""

import os
import uuid

import httpx
import pytest

os.environ["ANFAIR_RUN_WORKER"] = "0"

from app import main as app_main  # noqa: E402
from app import rag  # noqa: E402
from app.db import close_pool, get_pool  # noqa: E402

SUPABASE_URL = "http://127.0.0.1:54331"
ANON_KEY = (
    "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9."
    "eyJpc3MiOiJzdXBhYmFzZS1kZW1vIiwicm9sZSI6ImFub24iLCJleHAiOjE5ODM4MTI5OTZ9."
    "CRXP1A7WOeoJeXxjNni43kdQwgnWNReilDMblYTn_I0"
)
EMAIL, PASSWORD = "pilot@anfair.dev", "pilotpass123"

FULL_RESULTS = {
    "registry_lookup": {
        "legal_form": "Spoločnosť s ručením obmedzeným", "active": True,
        "nace_code": "6201", "established_on": "2015-03-01",
    },
    "financial_growth": {
        "revenue_current_year": 512000, "revenue_previous_year": 420000,
        "revenue_growth_pct": 21.9, "period": "2025-01..2025-12",
    },
    "ad_pixel_detect": {
        "ad_platforms_detected": ["google_ads"],
        "google_ads_conversion_id": "AW-123456789", "meta_pixel_id": None,
    },
    "tech_failure_grade": {
        "mobile_lighthouse_score": 34, "https_enabled": True,
        "footer_copyright_year": 2021, "tech_stack": ["WordPress"],
    },
}


async def _sign_in() -> str:
    async with httpx.AsyncClient() as client:
        resp = await client.post(
            f"{SUPABASE_URL}/auth/v1/token?grant_type=password",
            headers={"apikey": ANON_KEY},
            json={"email": EMAIL, "password": PASSWORD},
        )
        resp.raise_for_status()
        return resp.json()["access_token"]


async def _make_lead(pool, ico: str = "99999902"):
    org_id = await pool.fetchval(
        """select om.org_id from organization_members om
           join auth.users u on u.id = om.user_id where u.email = $1""",
        EMAIL,
    )
    lens_id = await pool.fetchval(
        "select id from lenses where org_id is null and name = 'Performance & Growth'"
    )
    company_id = await pool.fetchval(
        """insert into companies (country, ico, name, source)
           values ('SK', $1, 'RAG Test s.r.o.', 'test')
           on conflict (country, ico) do update set updated_at = now()
           returning id""",
        ico,
    )
    lead_id = await pool.fetchval(
        """insert into leads (org_id, company_id, lens_id, status)
           values ($1, $2, $3, 'new')
           on conflict (org_id, company_id, lens_id) do update
             set updated_at = now(), status = 'new'
           returning id""",
        org_id, company_id, lens_id,
    )
    await pool.execute("delete from scrape_jobs where lead_id = $1", lead_id)
    for key, result in FULL_RESULTS.items():
        params = (
            {"url": "https://ragtest.example.sk"}
            if key in ("ad_pixel_detect", "tech_failure_grade")
            else {"country": "SK", "ico": ico}
        )
        await pool.execute(
            """insert into scrape_jobs
                 (org_id, lead_id, scraper_key, params, status, result,
                  credits_deducted, finished_at)
               values ($1, $2, $3, $4, 'succeeded', $5, true, now())""",
            org_id, lead_id, key, params, result,
        )
    return org_id, lead_id


@pytest.mark.asyncio
async def test_step_a_assembles_only_scraped_facts():
    pool = await get_pool()
    _, lead_id = await _make_lead(pool)

    facts_id, facts, source_urls = await rag.assemble_facts(lead_id)

    assert facts["company_name"] == "RAG Test s.r.o."
    assert facts["revenue_growth_pct"] == 21.9
    assert facts["ad_platforms_detected"] == ["google_ads"]
    assert facts["mobile_lighthouse_score"] == 34
    assert facts["website_url"] == "https://ragtest.example.sk"
    # meta_pixel_id is null in the job result -> must NOT appear as a fact.
    assert "meta_pixel_id" not in facts
    assert "https://api.statistics.sk/rpo/v1" in source_urls

    stored = await pool.fetchval(
        "select facts from extraction_facts where id = $1", uuid.UUID(facts_id)
    )
    assert stored == facts
    await close_pool()


@pytest.mark.asyncio
async def test_chain_valid_first_attempt(monkeypatch):
    pool = await get_pool()
    _, lead_id = await _make_lead(pool)

    async def fake_draft(facts, lens_instructions, avoid_claims, sender=None):
        assert avoid_claims == []
        return f"Your revenue grew {facts['revenue_growth_pct']}% last year."

    async def fake_validate(facts, draft_text):
        return True, []

    monkeypatch.setattr(rag, "step_b_draft", fake_draft)
    monkeypatch.setattr(rag, "step_c_validate", fake_validate)

    outcome = await rag.draft_with_validation(lead_id, "lens instructions")
    assert outcome.valid is True
    assert outcome.attempts == 1
    assert outcome.fallback_used is False

    validation = await pool.fetchrow(
        "select result from draft_validations where draft_id = $1",
        uuid.UUID(outcome.draft_id),
    )
    assert validation["result"] == "valid"
    await close_pool()


@pytest.mark.asyncio
async def test_chain_falls_back_after_two_invalid(monkeypatch):
    pool = await get_pool()
    _, lead_id = await _make_lead(pool)
    await pool.execute("delete from drafts where lead_id = $1", lead_id)

    attempts_seen = []

    async def fake_draft(facts, lens_instructions, avoid_claims, sender=None):
        attempts_seen.append(list(avoid_claims))
        return "You won Slovak Retailer of the Year 2025."  # never in facts

    async def fake_validate(facts, draft_text):
        return False, ["won Slovak Retailer of the Year 2025"]

    monkeypatch.setattr(rag, "step_b_draft", fake_draft)
    monkeypatch.setattr(rag, "step_c_validate", fake_validate)

    outcome = await rag.draft_with_validation(lead_id, "lens instructions")
    assert outcome.fallback_used is True
    assert outcome.valid is False
    # Retry was informed: attempt 2 received attempt 1's unsupported claims.
    assert attempts_seen == [[], ["won Slovak Retailer of the Year 2025"]]
    # The fallback text interpolates only verified facts.
    assert "21,9 %" in outcome.draft_text  # Slovak decimal comma
    assert "Retailer of the Year" not in outcome.draft_text

    status = await pool.fetchval("select status from leads where id = $1", lead_id)
    assert status == "needs_manual_review"
    drafts = await pool.fetch(
        "select attempt_number, model from drafts where lead_id = $1 order by attempt_number",
        lead_id,
    )
    # LLM attempts carry the draft-role model label (whatever provider the
    # environment resolves to); only the fallback is marked as such.
    from app.llm import model_name

    draft_label = model_name("draft")
    assert [d["model"] for d in drafts] == [
        draft_label, draft_label, "template_fallback",
    ]
    await close_pool()


@pytest.mark.asyncio
async def test_draft_route_enqueues_and_bills_once(monkeypatch):
    """Drafting is queued now, so the route's contract is about money and
    admission, not about the letter: charge on accept, refuse when broke,
    never admit a lead that is not yours, and never buy the same letter
    twice."""
    token = await _sign_in()
    pool = await get_pool()
    org_id, lead_id = await _make_lead(pool)
    await pool.execute("delete from draft_jobs where lead_id = $1", lead_id)

    transport = httpx.ASGITransport(app=app_main.app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        headers = {"Authorization": f"Bearer {token}"}

        # Zero balance -> 402, nothing charged, no job left behind.
        await pool.execute(
            "update internal_wallets set balance_credits = 0 where org_id = $1", org_id
        )
        resp = await client.post(f"/leads/{lead_id}/draft", headers=headers)
        assert resp.status_code == 402
        assert await pool.fetchval(
            "select count(*) from draft_jobs where lead_id = $1", lead_id
        ) == 0

        # A lead that isn't yours -> 404 before any charge.
        await pool.execute(
            "update internal_wallets set balance_credits = 50 where org_id = $1", org_id
        )
        resp = await client.post(f"/leads/{uuid.uuid4()}/draft", headers=headers)
        assert resp.status_code == 404
        assert await pool.fetchval(
            "select balance_credits from internal_wallets where org_id = $1", org_id
        ) == 50

        # Funded -> 202 with a queued job; step_b(15) + step_c(3) charged.
        resp = await client.post(f"/leads/{lead_id}/draft", headers=headers)
        assert resp.status_code == 202, resp.text
        job_id = resp.json()["draft_job_id"]
        assert await pool.fetchval(
            "select status from draft_jobs where id = $1", uuid.UUID(job_id)
        ) == "queued"
        balance_after_first = await pool.fetchval(
            "select balance_credits from internal_wallets where org_id = $1", org_id
        )
        assert balance_after_first == 50 - 18

        # A second click while one is in flight returns the same job and does
        # not charge again.
        resp = await client.post(f"/leads/{lead_id}/draft", headers=headers)
        assert resp.status_code == 202
        assert resp.json()["draft_job_id"] == job_id
        assert await pool.fetchval(
            "select balance_credits from internal_wallets where org_id = $1", org_id
        ) == balance_after_first

    await close_pool()


@pytest.mark.asyncio
async def test_draft_job_failure_refunds_both_charges(monkeypatch):
    """The refund moved with the work: when the chain cannot run at all, the
    worker gives back exactly what the route took."""
    from app.llm import LLMNotConfigured
    from app import worker

    def unconfigured():
        raise LLMNotConfigured()

    # Fail inside the chain the way an unconfigured provider would.
    monkeypatch.setattr("app.rag.get_provider", unconfigured)

    token = await _sign_in()
    pool = await get_pool()
    org_id, lead_id = await _make_lead(pool)
    await pool.execute("delete from draft_jobs where lead_id = $1", lead_id)
    await pool.execute(
        "update internal_wallets set balance_credits = 50 where org_id = $1", org_id
    )

    transport = httpx.ASGITransport(app=app_main.app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post(
            f"/leads/{lead_id}/draft",
            headers={"Authorization": f"Bearer {token}"},
        )
    assert resp.status_code == 202
    job_id = uuid.UUID(resp.json()["draft_job_id"])
    assert await pool.fetchval(
        "select balance_credits from internal_wallets where org_id = $1", org_id
    ) == 50 - 18

    # Claim and run exactly this job. poll_once would also sweep up whatever
    # else the suite left queued, and those refunds land in the same wallet.
    claimed = await pool.fetchrow(
        """update draft_jobs set status = 'running', started_at = now()
           where id = $1
           returning id, org_id, lead_id, credits_deducted""",
        job_id,
    )
    await worker.run_draft_job(claimed)

    job = await pool.fetchrow(
        "select status, error from draft_jobs where id = $1", job_id
    )
    assert job["status"] == "failed"
    assert "LLMNotConfigured" in job["error"]
    assert await pool.fetchval(
        "select balance_credits from internal_wallets where org_id = $1", org_id
    ) == 50

    await close_pool()


@pytest.mark.asyncio
async def test_transport_failure_does_not_read_as_a_lying_draft(monkeypatch):
    """A dropped connection during fact-checking must not be mistaken for a
    verdict. Before this, two network blips demoted a sound lead to
    needs_manual_review and shipped the flat template letter."""
    import httpx

    from app import rag

    pool = await get_pool()
    _, lead_id = await _make_lead(pool)

    async def fake_draft(facts, lens_instructions, avoid_claims, sender=None):
        return "Dobrý deň,\n\ntest.\n\nS pozdravom"

    async def dead_network(facts, draft_text):
        raise httpx.ConnectError("all connection attempts failed")

    monkeypatch.setattr(rag, "step_b_draft", fake_draft)
    monkeypatch.setattr(rag, "step_c_validate", dead_network)

    with pytest.raises(httpx.ConnectError):
        await rag.draft_with_validation(lead_id, "inštrukcie")

    # The lead keeps its status: nothing was proven wrong with it.
    status = await pool.fetchval("select status from leads where id = $1", lead_id)
    assert status != "needs_manual_review"
    await close_pool()
