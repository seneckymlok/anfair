"""End-to-end integration test for /orchestrate + the worker.

Everything is real — the local Supabase Postgres, a real signed ES256 JWT from
the local auth server, the actual dispatch SQL, the actual worker claim loop,
and live scraper calls against the public RPO API and a real website. The only
stub is resolve_lens_request (the Haiku call), because no Anthropic key is
configured in this environment; its output shape is pinned by the LensRequest
model either way.

Run:  ./.venv/bin/python -m pytest tests/ -x -q
"""

import os

import httpx
import pytest

os.environ["ANFAIR_RUN_WORKER"] = "0"  # the test drives the worker manually

from app import main as app_main  # noqa: E402
from app.agent import LensRequest  # noqa: E402
from app.db import close_pool, get_pool  # noqa: E402
from app.worker import poll_once  # noqa: E402

SUPABASE_URL = "http://127.0.0.1:54331"
ANON_KEY = (
    "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9."
    "eyJpc3MiOiJzdXBhYmFzZS1kZW1vIiwicm9sZSI6ImFub24iLCJleHAiOjE5ODM4MTI5OTZ9."
    "CRXP1A7WOeoJeXxjNni43kdQwgnWNReilDMblYTn_I0"
)
EMAIL, PASSWORD = "pilot@anfair.dev", "pilotpass123"

# Live scrape target, chosen because every behavior was verified by hand:
# ESET resolves in RPO but files PDF-only financials (so financial_growth
# fails AND refunds, exercising that path inside the full flow); bepon.sk
# carries both ad tags inline and runs PrestaShop over valid HTTPS.
TARGETS = [
    {
        "country": "SK",
        "ico": "31333532",
        "name": "ESET, spol. s r.o.",
        "url": "https://www.bepon.sk",
    }
]


async def _sign_in() -> str:
    async with httpx.AsyncClient() as client:
        resp = await client.post(
            f"{SUPABASE_URL}/auth/v1/token?grant_type=password",
            headers={"apikey": ANON_KEY},
            json={"email": EMAIL, "password": PASSWORD},
        )
        resp.raise_for_status()
        return resp.json()["access_token"]


@pytest.mark.live
@pytest.mark.asyncio
async def test_orchestrate_dispatch_and_worker(monkeypatch):
    """Live verification against real sources: ESET in the SK registry, real
    ad pixels on bepon.sk, a real PDF-only financial filing. Opt-in, because
    a ministry's slow minute must not fail the whole suite; the deterministic
    twin of this flow is test_dispatch_worker_billing_and_scoring below."""
    # A developer .env with a real PSI key must not turn this into a live
    # Lighthouse run; the test asserts the no-key behavior explicitly.
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "psi_api_key", None)

    async def fake_resolve(prompt: str) -> LensRequest:
        return LensRequest(
            persona="performance_marketer",
            region="SK",
            industry_keywords=["ad waste"],
            required_signals=["financial_growth", "ad_spend", "tech_failure"],
        )

    monkeypatch.setattr(app_main, "resolve_lens_request", fake_resolve)

    token = await _sign_in()
    pool = await get_pool()

    org_id = await pool.fetchval(
        """select om.org_id from organization_members om
           join auth.users u on u.id = om.user_id where u.email = $1""",
        EMAIL,
    )
    # Deterministic starting state: no leftovers from previous runs.
    await pool.execute("delete from scrape_jobs where org_id = $1", org_id)
    await pool.execute("delete from leads where org_id = $1", org_id)
    await pool.execute(
        "update internal_wallets set balance_credits = 100 where org_id = $1", org_id
    )
    start_balance = 100

    transport = httpx.ASGITransport(app=app_main.app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post(
            "/orchestrate",
            headers={"Authorization": f"Bearer {token}"},
            json={"prompt": "find ad waste in SK", "targets": TARGETS},
            timeout=30,
        )
    assert resp.status_code == 200, resp.text
    body = resp.json()

    # The Performance & Growth system lens must be the match.
    assert body["lens_name"] == "Performance & Growth"
    assert body["leads_created"] == 1
    # All four lens scrapers are implemented and this target satisfies
    # every param requirement (SK + ico + url), so all four enqueue.
    assert body["jobs_enqueued"] == {
        "registry_lookup": 1,
        "financial_growth": 1,
        "ad_pixel_detect": 1,
        "tech_failure_grade": 1,
        "contact_discovery": 1,
    }
    assert body["jobs_skipped"] == {}
    assert body["stopped_early_insufficient_credits"] is False
    # parse(1) + registry(1) + financial(3) + pixel(2) + tech(5)
    # + contacts(2) = 14
    assert body["credit_balance"] == start_balance - 14

    # Drive the worker until the queue drains (live scrapes, allow a few polls).
    for _ in range(10):
        claimed = await poll_once()
        if claimed == 0:
            pending = await pool.fetchval(
                "select count(*) from scrape_jobs where status in ('queued','running') and org_id = $1",
                org_id,
            )
            if pending == 0:
                break

    jobs = {
        row["scraper_key"]: row
        for row in await pool.fetch(
            "select scraper_key, status, result, error from scrape_jobs where org_id = $1",
            org_id,
        )
    }
    reg = jobs["registry_lookup"]
    assert reg["status"] == "succeeded", reg["error"]
    assert reg["result"]["legal_form"] == "Spoločnosť s ručením obmedzeným"
    assert reg["result"]["active"] is True
    assert reg["result"]["nace_code"] == "6290"

    pix = jobs["ad_pixel_detect"]
    assert pix["status"] == "succeeded", pix["error"]
    assert "google_ads" in pix["result"]["ad_platforms_detected"]
    assert "meta" in pix["result"]["ad_platforms_detected"]
    assert pix["result"]["google_ads_conversion_id"] == "AW-11406868611"

    # ESET's financials are PDF-only filings — this job MUST fail and refund.
    fin = jobs["financial_growth"]
    assert fin["status"] == "failed"
    assert "PDF-only" in fin["error"]

    tech = jobs["tech_failure_grade"]
    assert tech["status"] == "succeeded", tech["error"]
    assert tech["result"]["https_enabled"] is True
    assert tech["result"]["mobile_lighthouse_score"] is None  # no PSI key here
    assert "PrestaShop" in tech["result"]["tech_stack"]

    # Successful jobs keep their charge; the failed financial job refunds 3.
    final_balance = await pool.fetchval(
        "select balance_credits from internal_wallets where org_id = $1", org_id
    )
    assert final_balance == start_balance - 14 + 3

    # Scoring ran automatically when the last job finished. With real data:
    # ad_spend passes (35); financial fails (no growth data); tech_failure
    # fails (https fine, no lighthouse score, no stale copyright) -> 35, no flag.
    lead = await pool.fetchrow(
        "select priority_score, priority_flag from leads where org_id = $1", org_id
    )
    assert lead["priority_score"] == 35
    assert lead["priority_flag"] is None

    await close_pool()


@pytest.mark.asyncio
async def test_scoring_flags_full_pass_lead():
    """Prove the HIGH_PRIORITY_WASTE flag path with a synthetic lead whose
    jobs carry results shaped exactly like the live scrapers produce them.
    (Real targets can't guarantee all three signals at once.)"""
    from app.scoring import score_lead

    pool = await get_pool()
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
           values ('SK', '99999901', 'Synthetic Full Pass s.r.o.', 'test')
           on conflict (country, ico) do update set updated_at = now()
           returning id"""
    )
    lead_id = await pool.fetchval(
        """insert into leads (org_id, company_id, lens_id, status)
           values ($1, $2, $3, 'new')
           on conflict (org_id, company_id, lens_id) do update set updated_at = now()
           returning id""",
        org_id, company_id, lens_id,
    )
    await pool.execute("delete from scrape_jobs where lead_id = $1", lead_id)
    for key, result in {
        "registry_lookup": {
            "legal_form": "Spoločnosť s ručením obmedzeným", "active": True,
        },
        "financial_growth": {
            "revenue_current_year": 900000, "revenue_previous_year": 600000,
            "revenue_growth_pct": 50.0, "period": "2025-01..2025-12",
        },
        "ad_pixel_detect": {
            "ad_platforms_detected": ["google_ads"],
            "google_ads_conversion_id": "AW-123456789", "meta_pixel_id": None,
        },
        "tech_failure_grade": {
            "mobile_lighthouse_score": 31, "https_enabled": True,
            "footer_copyright_year": None, "tech_stack": ["WordPress"],
        },
    }.items():
        await pool.execute(
            """insert into scrape_jobs
                 (org_id, lead_id, scraper_key, params, status, result,
                  credits_deducted, finished_at)
               values ($1, $2, $3, '{}', 'succeeded', $4, true, now())""",
            org_id, lead_id, key, result,
        )
    # The fourth signal is a standing feed keyed on IČO rather than a scrape,
    # so a full pass needs a won contract inside the window as well.
    await pool.execute(
        """insert into procurement_awards
             (notice_number, country, winner_ico, winner_name, buyer_name,
              title, amount, currency, publication_date, source_url)
           values ('TEST-0001', 'SK', '99999901', 'Synthetic Full Pass s.r.o.',
                   'Mesto Test', 'Testovacia zákazka', 100000, 'EUR',
                   current_date - 10, 'https://example.test/notice')
           on conflict (notice_number, winner_ico) do nothing"""
    )

    outcome = await score_lead(lead_id)
    # ux_failure (0032) reads accessibility_score off the same
    # tech_failure_grade result; the stub above carries none, so it evaluates
    # False and contributes nothing — the 100 stands, unchanged from before
    # 0032, with ux_failure now present in the signals dict as a real (failed)
    # evaluation rather than absent from it.
    assert outcome == {
        "score": 100,
        "flag": "HIGH_PRIORITY_WASTE",
        "signals": {
            "financial_growth": True, "ad_spend": True,
            "tech_failure": True, "recent_award": True, "ux_failure": False,
        },
    }

    lead = await pool.fetchrow(
        "select priority_score, priority_flag from leads where id = $1", lead_id
    )
    assert lead["priority_score"] == 100
    assert lead["priority_flag"] == "HIGH_PRIORITY_WASTE"

    # Stale financials must break the financial signal even with high growth.
    await pool.execute(
        """update scrape_jobs set result = jsonb_set(result, '{period}', '"2014-01..2014-12"')
           where lead_id = $1 and scraper_key = 'financial_growth'""",
        lead_id,
    )
    outcome = await score_lead(lead_id)
    assert outcome["signals"]["financial_growth"] is False
    # 100 minus financial_growth's 30: the other three signals stand, and
    # three of four still clears the threshold. Intended: a company with a
    # fresh public contract, live ad spend and a broken site is worth flagging
    # whether or not its most recent filing is recent.
    assert outcome["score"] == 70
    assert outcome["flag"] == "HIGH_PRIORITY_WASTE"

    # Without the win, the same lead drops below the bar: timing is what
    # carried it, which is the whole point of scoring the event.
    #
    # What is left is ad_spend (30, strong for this persona) plus tech_failure
    # (10, supporting) = 40 against a bar of 60 — a direct demonstration of the
    # calibration rule in 0030: two strong signals qualify, one strong plus a
    # supporting one never does.
    await pool.execute(
        "delete from procurement_awards where notice_number = 'TEST-0001'"
    )
    outcome = await score_lead(lead_id)
    assert outcome["score"] == 40
    assert outcome["flag"] is None

    await close_pool()


@pytest.mark.asyncio
async def test_prompt_only_hunt_selects_from_pool(monkeypatch):
    """No targets pasted: the agent's parsed criteria (stubbed — no API key
    here) drive a deterministic SQL selection from the registry pool, minus
    existing leads and DNC. Every selected company is a traceable row."""
    from app.agent import LensRequest

    async def fake_resolve(prompt: str) -> LensRequest:
        return LensRequest(
            persona="performance_marketer", region="SK",
            industry_keywords=["software"],
            required_signals=["financial_growth"],
            # NACE 99 (extraterritorial orgs) is practically absent from the
            # real ingested pool, so ranked selection can't be perturbed by
            # whatever genuine companies the dev database has accumulated.
            nace_prefixes=["99"], target_count=2,
        )

    monkeypatch.setattr(app_main, "resolve_lens_request", fake_resolve)

    token = await _sign_in()
    pool = await get_pool()
    org_id = await pool.fetchval(
        """select om.org_id from organization_members om
           join auth.users u on u.id = om.user_id where u.email = $1""",
        EMAIL,
    )
    await pool.execute(
        "update internal_wallets set balance_credits = 100 where org_id = $1", org_id
    )
    # Seeded pool: three software companies, one e-shop. One software company
    # is already this org's lead and must NOT be re-selected.
    ids = {}
    for ico, name, nace in [
        ("60000001", "Softy One s.r.o.", "99010"),
        ("60000002", "Softy Two s.r.o.", "99090"),
        ("60000003", "Softy Three s.r.o.", "99020"),
        ("60000004", "Shop One s.r.o.", "47910"),
    ]:
        ids[ico] = await pool.fetchval(
            """insert into companies (country, ico, name, nace_code, source)
               values ('SK', $1, $2, $3, 'registeruz_ingest')
               on conflict (country, ico) do update
                 set nace_code = excluded.nace_code, source = excluded.source,
                     updated_at = now()
               returning id""",
            ico, name, nace,
        )
    lens_id = await pool.fetchval(
        "select id from lenses where org_id is null limit 1"
    )
    await pool.execute(
        """insert into leads (org_id, company_id, lens_id, status)
           values ($1, $2, $3, 'contacted')
           on conflict (org_id, company_id, lens_id) do nothing""",
        org_id, ids["60000001"], lens_id,
    )

    transport = httpx.ASGITransport(app=app_main.app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post(
            "/orchestrate",
            headers={"Authorization": f"Bearer {token}"},
            json={"prompt": "find growing SK software companies, top 2"},
            timeout=30,
        )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["auto_selected"] is True
    # Exactly 2, all NACE-62, never the existing lead, never the e-shop.
    assert len(body["selected_companies"]) == 2
    assert set(body["selected_companies"]) <= {
        "Softy Two s.r.o.", "Softy Three s.r.o.",
    }

    # Poolless criteria fail honestly and refund the parse credit.
    async def fake_resolve_neverland(prompt: str) -> LensRequest:
        return LensRequest(
            persona="performance_marketer", region="SK",
            nace_prefixes=["0119999"], target_count=5,
        )
    monkeypatch.setattr(app_main, "resolve_lens_request", fake_resolve_neverland)
    balance_before = await pool.fetchval(
        "select balance_credits from internal_wallets where org_id = $1", org_id
    )
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post(
            "/orchestrate",
            headers={"Authorization": f"Bearer {token}"},
            json={"prompt": "find unicorn farmers"},
            timeout=30,
        )
    assert resp.status_code == 422
    assert resp.json()["detail"]["error"] == "no_matching_companies"
    balance_after = await pool.fetchval(
        "select balance_credits from internal_wallets where org_id = $1", org_id
    )
    assert balance_after == balance_before  # parse credit refunded

    await close_pool()
