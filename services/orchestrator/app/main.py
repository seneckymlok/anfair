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

from . import credits, dispatch, rag, telemetry, worker
from .agent import LensRequest, resolve_lens_request
from .auth import Identity, get_identity
from .credits import require_credits
from .db import close_pool, get_pool
from .llm import LLMNotConfigured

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
    # Set for auto-selected hunts: the goal contract the worker keeps filling.
    hunt_id: str | None = None
    requested_count: int | None = None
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
    telemetry.bind(org_id=identity.org_id, purpose="orchestrator_parse")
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
    targets = [t.model_dump() for t in body.targets] if body.targets else []
    auto_selected = False
    hunt_id = None

    async with pool.acquire() as conn:
        if not targets:
            # Deterministic, ranked selection: the agent only classified
            # (region, NACE, count); companies come from the registry-fed
            # pool via dispatch.select_candidates. No LLM invents a company.
            targets = await dispatch.select_candidates(
                conn, identity.org_id, lens_request.region,
                lens_request.nace_prefixes, lens_request.target_count,
            )
            if not targets:
                await credits.refund(identity.org_id, "ai.orchestrator_parse")
                raise HTTPException(
                    status_code=422,
                    detail={
                        "error": "no_matching_companies",
                        "message": (
                            "V registrovom fonde nie sú žiadne neoslovené firmy pre "
                            f"{lens_request.region}"
                            + (f" / NACE {','.join(lens_request.nace_prefixes)}"
                               if lens_request.nace_prefixes else "")
                            + ". Vložte ciele ručne alebo rozšírte zadanie."
                        ),
                    },
                )
            auto_selected = True
            # The hunt contract: requested_count qualified leads. The worker
            # refills from the pool every time research settles short of it.
            hunt_id = await conn.fetchval(
                """insert into hunts
                     (org_id, lens_id, prompt, requested_count, criteria)
                   values ($1, $2, $3, $4, $5)
                   returning id""",
                identity.org_id, lens["id"], body.prompt,
                lens_request.target_count,
                {
                    "region": lens_request.region,
                    "nace_prefixes": lens_request.nace_prefixes,
                },
            )

        stats = await dispatch.dispatch_targets(
            conn, identity.org_id, lens, targets, hunt_id=hunt_id,
        )

    balance = await pool.fetchval(
        "select balance_credits from internal_wallets where org_id = $1",
        identity.org_id,
    )

    return OrchestrateResponse(
        lens_request=lens_request,
        lens_id=str(lens["id"]),
        lens_name=lens["name"],
        hunt_id=str(hunt_id) if hunt_id else None,
        requested_count=lens_request.target_count if auto_selected else None,
        leads_created=stats["leads_created"],
        jobs_enqueued=stats["jobs_enqueued"],
        jobs_skipped=stats["jobs_skipped"],
        stopped_early_insufficient_credits=stats["stopped_early"],
        targets_skipped_dnc=stats["targets_skipped_dnc"],
        auto_selected=auto_selected,
        selected_companies=(
            [t.get("name") or t["ico"] for t in targets] if auto_selected else []
        ),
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
    telemetry.bind(org_id=identity.org_id, lead_id=lead_id, purpose="draft")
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
