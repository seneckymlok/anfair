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

# Live scrape targets, chosen because their behavior was verified by hand:
# ESET resolves in RPO; bepon.sk carries both ad tags inline.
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


@pytest.mark.asyncio
async def test_orchestrate_dispatch_and_worker(monkeypatch):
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
    # Deterministic starting state.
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
    # Implemented scrapers with satisfiable params are enqueued...
    assert body["jobs_enqueued"] == {"registry_lookup": 1, "ad_pixel_detect": 1}
    # ...and the unimplemented ones are skipped BEFORE any credit is spent.
    assert body["jobs_skipped"] == {
        "financial_growth": "not implemented yet",
        "tech_failure_grade": "not implemented yet",
    }
    assert body["stopped_early_insufficient_credits"] is False
    # parse(1) + registry_lookup(1) + ad_pixel_detect(2) = 4
    assert body["credit_balance"] == start_balance - 4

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

    # Successful jobs keep their charge: balance is unchanged after the run.
    final_balance = await pool.fetchval(
        "select balance_credits from internal_wallets where org_id = $1", org_id
    )
    assert final_balance == start_balance - 4

    await close_pool()
