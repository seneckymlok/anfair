"""Anfair orchestrator service.

Routes:
  GET  /health                liveness + db check, no auth
  GET  /me                    verified identity + wallet balance
  POST /orchestrate           prompt -> LensRequest -> lens -> leads + paid jobs
  POST /leads/{id}/draft      3-step RAG chain -> validated outreach draft

The job worker runs in-process (a background task started on lifespan) so local
development needs exactly one command. A dedicated worker deployment can later
run `python -m app.worker_main` with the API's worker disabled via
ANFAIR_RUN_WORKER=0; nothing about the queue changes.
"""

import asyncio
import logging
import os
from contextlib import asynccontextmanager
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel, Field

from . import credits, rag, worker
from .agent import LensRequest, resolve_lens_request
from .auth import Identity, get_identity
from .credits import require_credits
from .db import close_pool, get_pool
from .llm import LLMNotConfigured
from .scrapers import SCRAPERS, URL_SCRAPERS

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("anfair.api")


@asynccontextmanager
async def lifespan(app: FastAPI):
    await get_pool()
    worker_task: asyncio.Task | None = None
    if os.environ.get("ANFAIR_RUN_WORKER", "1") != "0":
        worker_task = asyncio.create_task(worker.run_forever())
    yield
    if worker_task is not None:
        worker_task.cancel()
    await close_pool()


app = FastAPI(title="Anfair Orchestrator", lifespan=lifespan)


@app.get("/health")
async def health():
    pool = await get_pool()
    ok = await pool.fetchval("select 1")
    return {"status": "ok" if ok == 1 else "degraded"}


@app.get("/me")
async def me(identity: Identity = Depends(get_identity)):
    pool = await get_pool()
    balance = await pool.fetchval(
        "select balance_credits from internal_wallets where org_id = $1",
        identity.org_id,
    )
    return {
        "user_id": str(identity.user_id),
        "org_id": str(identity.org_id),
        "role": identity.role,
        "credit_balance": balance,
    }


class Target(BaseModel):
    country: str = Field(pattern="^(SK|CZ)$")
    ico: str = Field(min_length=6, max_length=10)
    name: str | None = None
    url: str | None = None


class OrchestrateRequest(BaseModel):
    prompt: str = Field(min_length=3, max_length=2000)
    # Optional override. Without it, targets are selected from the ingested
    # companies pool by the criteria the agent parses out of the prompt.
    targets: list[Target] | None = Field(default=None, max_length=100)


class OrchestrateResponse(BaseModel):
    lens_request: LensRequest
    lens_id: str
    lens_name: str
    leads_created: int
    jobs_enqueued: dict[str, int]
    jobs_skipped: dict[str, str]
    stopped_early_insufficient_credits: bool
    targets_skipped_dnc: int = 0
    auto_selected: bool = False
    selected_companies: list[str] = []
    credit_balance: int


async def _match_lens(org_id: UUID, request: LensRequest):
    """Best lens for the resolved persona: the org's own custom lens first,
    then a system lens (org_id null). No fuzzy fallback — an unmatched persona
    is a 422, not a silent guess."""
    pool = await get_pool()
    row = await pool.fetchrow(
        """select id, name, scraper_keys from lenses
           where persona = $1 and (org_id = $2 or org_id is null)
           order by org_id nulls last
           limit 1""",
        request.persona, org_id,
    )
    if row is None:
        raise HTTPException(
            status_code=422,
            detail={
                "error": "no_lens_for_persona",
                "persona": request.persona,
                "message": "No Lens exists for this persona yet.",
            },
        )
    return row


@app.post("/orchestrate", response_model=OrchestrateResponse)
async def orchestrate(
    body: OrchestrateRequest,
    identity: Identity = Depends(require_credits("ai.orchestrator_parse")),
):
    # The parse credit is already deducted by the dependency; if the agent
    # itself cannot run, give it back — nothing was produced.
    try:
        lens_request = await resolve_lens_request(body.prompt)
    except LLMNotConfigured:
        await credits.refund(identity.org_id, "ai.orchestrator_parse")
        raise HTTPException(
            status_code=503,
            detail={
                "error": "not_configured",
                "message": (
                    "No LLM provider is configured on the orchestrator. Set "
                    "ANFAIR_GEMINI_API_KEY or ANFAIR_ANTHROPIC_API_KEY."
                ),
            },
        )
    except Exception as exc:
        await credits.refund(identity.org_id, "ai.orchestrator_parse")
        log.exception("orchestrator agent failed")
        raise HTTPException(status_code=502, detail={"error": "agent_failed"}) from exc

    lens = await _match_lens(identity.org_id, lens_request)

    pool = await get_pool()
    targets = body.targets
    auto_selected = False
    if not targets:
        # Deterministic selection: the agent only classified (region, NACE,
        # count); companies come from the registry-fed pool, minus everything
        # this org already has as a lead or has sworn off. No LLM invents
        # a company here — every target is a traceable registry row.
        nace_clause = ""
        params: list = [identity.org_id, lens_request.region]
        if lens_request.nace_prefixes:
            patterns = [f"{p.rstrip('%')}%" for p in lens_request.nace_prefixes]
            params.append(patterns)
            nace_clause = f"and c.nace_code like any(${len(params)})"
        params.append(lens_request.target_count)
        rows = await pool.fetch(
            f"""select c.country, c.ico, c.name
                from companies c
                where c.country = $2
                  and c.source = 'registeruz_ingest'
                  and c.name !~* 'v likvid|v konkurz'
                  {nace_clause}
                  and not exists (select 1 from leads l
                                  where l.org_id = $1 and l.company_id = c.id)
                  and not exists (select 1 from do_not_contact d
                                  where d.org_id = $1 and d.company_id = c.id)
                order by c.updated_at desc
                limit ${len(params)}""",
            *params,
        )
        if not rows:
            await credits.refund(identity.org_id, "ai.orchestrator_parse")
            raise HTTPException(
                status_code=422,
                detail={
                    "error": "no_matching_companies",
                    "message": (
                        "The registry pool has no untouched companies matching "
                        f"{lens_request.region}"
                        + (f" / NACE {','.join(lens_request.nace_prefixes)}"
                           if lens_request.nace_prefixes else "")
                        + " yet. Paste targets or widen the hunt."
                    ),
                },
            )
        targets = [
            Target(country=r["country"], ico=r["ico"], name=r["name"])
            for r in rows
        ]
        auto_selected = True
    leads_created = 0
    jobs_enqueued: dict[str, int] = {}
    jobs_skipped: dict[str, str] = {}
    stopped_early = False
    targets_skipped_dnc = 0

    # Skip decisions are made once, before spending anything: a scraper must be
    # implemented, and each target must carry the params it needs.
    for key in lens["scraper_keys"]:
        if key not in SCRAPERS:
            jobs_skipped[key] = "not implemented yet"

    async with pool.acquire() as conn:
        for target in targets:
            company_id = await conn.fetchval(
                """insert into companies (country, ico, name, source)
                   values ($1, $2, $3, 'orchestrate')
                   on conflict (country, ico) do update set updated_at = now()
                   returning id""",
                target.country, target.ico, target.name or target.ico,
            )
            # A url can come from the target (user-pasted, persisted for
            # everyone) or from a previous discovery run by any org —
            # companies is the shared registry layer, so a website found once
            # is a website known forever.
            if target.url:
                await conn.execute(
                    """update companies
                       set website_url = coalesce(website_url, $2),
                           website_checked_at = coalesce(website_checked_at, now())
                       where id = $1""",
                    company_id, target.url,
                )
                target_url = target.url
            else:
                target_url = await conn.fetchval(
                    "select website_url from companies where id = $1", company_id
                )
            # The org's do-not-contact registry is absolute: no lead, no jobs,
            # no credits spent on a company they've sworn off.
            dnc = await conn.fetchval(
                """select 1 from do_not_contact
                   where org_id = $1 and company_id = $2""",
                identity.org_id, company_id,
            )
            if dnc:
                targets_skipped_dnc += 1
                continue
            lead_id = await conn.fetchval(
                """insert into leads (org_id, company_id, lens_id, status)
                   values ($1, $2, $3, 'new')
                   on conflict (org_id, company_id, lens_id) do update
                     set updated_at = now()
                   returning id""",
                identity.org_id, company_id, lens["id"],
            )
            leads_created += 1

            if stopped_early:
                continue

            discovery_available = (
                "website_discovery" in lens["scraper_keys"]
                and "website_discovery" not in jobs_skipped
            )
            for key in lens["scraper_keys"]:
                if key in jobs_skipped:
                    continue
                if key == "website_discovery":
                    if target_url:
                        # Not recorded in jobs_skipped: per-target, and a known
                        # url is success, not a gap worth reporting.
                        continue
                    params = {
                        "country": target.country,
                        "ico": target.ico,
                        "name": target.name or target.ico,
                        # The worker enqueues (and bills) these the moment a
                        # url is verified; decided here so the lens stays the
                        # single source of which signals were asked for.
                        "follow_up_scrapers": [
                            k for k in lens["scraper_keys"]
                            if k in URL_SCRAPERS and k in SCRAPERS
                        ],
                    }
                elif key in URL_SCRAPERS:
                    if not target_url:
                        jobs_skipped.setdefault(
                            key,
                            "runs after website_discovery finds a url"
                            if discovery_available
                            else "target has no url",
                        )
                        continue
                    params = {"url": target_url}
                elif key == "financial_growth" and target.country != "SK":
                    jobs_skipped.setdefault(
                        key, "SK only (CZ has no free structured financials)"
                    )
                    continue
                else:
                    params = {"country": target.country, "ico": target.ico}

                job_id = await conn.fetchval(
                    """insert into scrape_jobs
                         (org_id, lead_id, scraper_key, params, credits_deducted)
                       values ($1, $2, $3, $4, false)
                       returning id""",
                    identity.org_id, lead_id, key, params,
                )
                try:
                    await credits.deduct(
                        identity.org_id, f"scrape.{key}", "scrape_job", job_id
                    )
                except credits.InsufficientCredits:
                    await conn.execute(
                        "delete from scrape_jobs where id = $1", job_id
                    )
                    stopped_early = True
                    break
                await conn.execute(
                    "update scrape_jobs set credits_deducted = true where id = $1",
                    job_id,
                )
                jobs_enqueued[key] = jobs_enqueued.get(key, 0) + 1

    balance = await pool.fetchval(
        "select balance_credits from internal_wallets where org_id = $1",
        identity.org_id,
    )

    return OrchestrateResponse(
        lens_request=lens_request,
        lens_id=str(lens["id"]),
        lens_name=lens["name"],
        leads_created=leads_created,
        jobs_enqueued=jobs_enqueued,
        jobs_skipped=jobs_skipped,
        stopped_early_insufficient_credits=stopped_early,
        targets_skipped_dnc=targets_skipped_dnc,
        auto_selected=auto_selected,
        selected_companies=[t.name or t.ico for t in targets] if auto_selected else [],
        credit_balance=balance,
    )


class DraftResponse(BaseModel):
    draft_id: str
    draft_text: str
    valid: bool
    attempts: int
    fallback_used: bool
    unsupported_claims: list[str]
    facts: dict
    credit_balance: int


@app.post("/leads/{lead_id}/draft", response_model=DraftResponse)
async def draft_lead(
    lead_id: UUID,
    identity: Identity = Depends(get_identity),
):
    """Run the 3-step chain for one lead. Charges ai.draft_step_b +
    ai.validate_step_c once each per request (internal retries are on us);
    both are refunded if the chain produces nothing."""
    pool = await get_pool()
    lens_instructions = await pool.fetchval(
        """select l.prompt_template
           from leads ld join lenses l on l.id = ld.lens_id
           where ld.id = $1 and ld.org_id = $2""",
        lead_id, identity.org_id,
    )
    if lens_instructions is None:
        raise HTTPException(status_code=404, detail={"error": "lead_not_found"})

    charged: list[str] = []
    try:
        for action in ("ai.draft_step_b", "ai.validate_step_c"):
            await credits.deduct(identity.org_id, action, "lead", lead_id)
            charged.append(action)
    except credits.InsufficientCredits:
        for action in charged:
            await credits.refund(identity.org_id, action, "lead", lead_id)
        raise HTTPException(
            status_code=402,
            detail={
                "error": "insufficient_credits",
                "message": "Your organization is out of Hunter Credits.",
            },
        )

    try:
        outcome = await rag.draft_with_validation(lead_id, lens_instructions)
    except LLMNotConfigured:
        for action in charged:
            await credits.refund(identity.org_id, action, "lead", lead_id)
        raise HTTPException(
            status_code=503,
            detail={
                "error": "not_configured",
                "message": (
                    "No LLM provider is configured on the orchestrator. Set "
                    "ANFAIR_GEMINI_API_KEY or ANFAIR_ANTHROPIC_API_KEY."
                ),
            },
        )
    except Exception as exc:
        for action in charged:
            await credits.refund(identity.org_id, action, "lead", lead_id)
        log.exception("RAG chain failed for lead %s", lead_id)
        raise HTTPException(status_code=502, detail={"error": "rag_failed"}) from exc

    balance = await pool.fetchval(
        "select balance_credits from internal_wallets where org_id = $1",
        identity.org_id,
    )
    return DraftResponse(
        draft_id=outcome.draft_id,
        draft_text=outcome.draft_text,
        valid=outcome.valid,
        attempts=outcome.attempts,
        fallback_used=outcome.fallback_used,
        unsupported_claims=outcome.unsupported_claims,
        facts=outcome.facts,
        credit_balance=balance,
    )
