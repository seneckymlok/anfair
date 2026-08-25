"""Anfair orchestrator service.

Routes:
  GET  /health                liveness + db check, no auth
  GET  /me                    verified identity + wallet balance
  POST /orchestrate           prompt -> LensRequest -> lens -> leads + paid jobs
  POST /leads/{id}/draft      enqueue the 3-step RAG chain (202); the worker
                              writes the letter and the UI polls it in

Neither route does slow work inline. Scraping never did; drafting stopped once
the LLM port began pacing calls to stay inside free-tier quotas, because a
burst of drafts would otherwise hold requests open for minutes. Both now enqueue
and return, which is also what makes the progress visible instead of hidden
inside a pending request.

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

from . import call_prep, clarify, credits, dispatch, rag, scheduler, telemetry, worker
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
    tasks: list[asyncio.Task] = []
    if os.environ.get("ANFAIR_RUN_WORKER", "1") != "0":
        tasks.append(asyncio.create_task(worker.run_forever()))
    # The scheduler is opt-in locally: a developer restarting the API all day
    # should not be pulling public registries on every reload. In deployment
    # it runs as its own process (python -m app.scheduler), and its advisory
    # locks make an accidental overlap harmless either way.
    if os.environ.get("ANFAIR_RUN_SCHEDULER", "0") != "0":
        tasks.append(asyncio.create_task(scheduler.run_forever()))
    yield
    for task in tasks:
        task.cancel()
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


class ResolvedCriteria(BaseModel):
    """What /clarify settled on, handed back verbatim.

    When present the agent is not re-run: the parse already happened during
    clarification and running it twice would charge twice and could resolve
    differently the second time, quietly contradicting the criteria the user
    just confirmed."""
    persona: str
    country: str = Field(pattern="^(SK|CZ)$")
    nace_prefixes: list[str] = Field(default_factory=list, max_length=24)
    region_codes: list[str] = Field(default_factory=list, max_length=16)
    cities: list[str] = Field(default_factory=list, max_length=16)
    signals: list[str] = Field(default_factory=list, max_length=8)
    count: int = Field(default=10, ge=1, le=100)


class OrchestrateRequest(BaseModel):
    prompt: str = Field(min_length=3, max_length=2000)
    # Optional override. Without it, targets are selected from the ingested
    # companies pool by the criteria the agent parses out of the prompt.
    targets: list[Target] | None = Field(default=None, max_length=100)
    criteria: ResolvedCriteria | None = None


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
    # How many untouched companies matched the criteria at all. When this is
    # below what was asked for, the answer is "that is everything I have",
    # not "here is your selection", and the UI says so.
    pool_matches: int | None = None
    credit_balance: int


async def _match_lens(org_id: UUID, request: LensRequest):
    """Best lens for the resolved persona: the org's own custom lens first,
    then a system lens (org_id null). No fuzzy fallback — an unmatched persona
    is a 422, not a silent guess."""
    pool = await get_pool()
    row = await pool.fetchrow(
        """select id, name, scraper_keys, signal_weights, priority_threshold
           from lenses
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


class ClarifyRequest(BaseModel):
    prompt: str = Field(min_length=3, max_length=2000)
    # Answers already given, keyed by question id. Values are the option
    # values; the count question carries a single numeric string.
    answers: dict[str, list[str]] = Field(default_factory=dict)
    # The criteria from the previous round. Present on every round after the
    # first, and its presence is what makes follow-up rounds skip the model —
    # without it each round re-parsed the same sentence and charged for it
    # again, so a three-question clarification cost three parse credits.
    criteria: ResolvedCriteria | None = None


class ClarifyResponse(BaseModel):
    ready: bool
    questions: list[dict] = []
    criteria: dict
    lens_id: str
    lens_name: str
    pool_matches: int
    estimate: dict
    credit_balance: int


@app.post("/clarify", response_model=ClarifyResponse)
async def clarify_route(
    body: ClarifyRequest,
    identity: Identity = Depends(require_credits("ai.orchestrator_parse")),
):
    """Resolve a prompt into criteria, and say what still needs asking.

    Charged the same single parse credit as /orchestrate used to be, and
    /orchestrate no longer charges it when handed resolved criteria — so a
    clarified hunt costs exactly what an unclarified one did, and asking
    questions is free.
    """
    telemetry.bind(org_id=identity.org_id, purpose="orchestrator_parse")

    if body.criteria is not None:
        # A later round of the same clarification: the sentence was already
        # parsed, so give this request's parse credit back and re-resolve from
        # what the user has confirmed instead of asking the model again.
        await credits.refund(identity.org_id, "ai.orchestrator_parse")
        lens_request = LensRequest(
            persona=body.criteria.persona,
            region=body.criteria.country,
            nace_prefixes=body.criteria.nace_prefixes,
            required_signals=body.criteria.signals,
            target_count=body.criteria.count,
        )
        prior_regions = body.criteria.region_codes
        prior_cities = body.criteria.cities
    else:
        try:
            lens_request = await resolve_lens_request(body.prompt)
        except LLMNotConfigured:
            await credits.refund(identity.org_id, "ai.orchestrator_parse")
            raise HTTPException(
                status_code=503,
                detail={"error": "not_configured", "message": "No LLM provider configured."},
            )
        except Exception as exc:
            await credits.refund(identity.org_id, "ai.orchestrator_parse")
            log.exception("orchestrator agent failed")
            raise HTTPException(status_code=502, detail={"error": "agent_failed"}) from exc
        prior_regions = []
        prior_cities = []

    lens = await _match_lens(identity.org_id, lens_request)
    answers = body.answers or {}

    # Answers override the parse; the prompt's own words fill anything unasked.
    regions = (
        answers.get("region")
        or prior_regions
        or clarify._mentions_region(body.prompt)
    )
    # Answer first, then the prompt. Naming a town in the prompt narrows to it
    # without being asked; the question only exists for the case where no
    # place was named at all and the industry is clustered enough that the
    # choice changes the result (see clarify.CITY_CONCENTRATION). Region stays
    # unasked either way -- nationwide is the right default for it.
    cities = (
        answers.get("city")
        or prior_cities
        or clarify._mentions_city(body.prompt)
    )
    signals = answers.get("signals") or clarify._mentions_signals(body.prompt)
    nace = answers.get("industry") or list(lens_request.nace_prefixes or [])
    count = None
    if answers.get("count"):
        try:
            count = max(1, min(100, int(answers["count"][0])))
        except (ValueError, IndexError):
            count = None

    criteria = clarify.Criteria(
        lens_request, region_codes=regions, signals=signals, count=count,
        cities=cities,
    )
    criteria.nace_prefixes = nace

    pool = await get_pool()
    # Before any count is quoted: a town too thin to fill the hunt widens to
    # its region here, so pool_matches and the estimate describe the search
    # that will actually run.
    await clarify.resolve_place(pool, identity.org_id, criteria)
    questions = await clarify.build_questions(
        pool, identity.org_id, body.prompt, criteria, set(answers.keys())
    )
    pool_matches = await dispatch.count_matching(
        pool, identity.org_id, criteria.country, criteria.nace_prefixes,
        regions=criteria.region_codes, cities=criteria.cities,
    )
    estimate = await clarify.estimate_cost(pool, lens, criteria.count)
    balance = await pool.fetchval(
        "select balance_credits from internal_wallets where org_id = $1",
        identity.org_id,
    )

    return ClarifyResponse(
        ready=len(questions) == 0,
        questions=questions,
        criteria=criteria.as_dict(),
        lens_id=str(lens["id"]),
        lens_name=lens["name"],
        pool_matches=pool_matches,
        estimate=estimate,
        credit_balance=balance,
    )


@app.post("/orchestrate", response_model=OrchestrateResponse)
async def orchestrate(
    body: OrchestrateRequest,
    identity: Identity = Depends(require_credits("ai.orchestrator_parse")),
):
    telemetry.bind(org_id=identity.org_id, purpose="orchestrator_parse")

    if body.criteria is not None:
        # Confirmed criteria: /clarify already paid for the parse, so give this
        # request's parse credit back rather than charging for the same work
        # twice.
        await credits.refund(identity.org_id, "ai.orchestrator_parse")
        lens_request = LensRequest(
            persona=body.criteria.persona,
            region=body.criteria.country,
            nace_prefixes=body.criteria.nace_prefixes,
            required_signals=body.criteria.signals,
            target_count=body.criteria.count,
        )
        return await _run_hunt(
            identity, body, lens_request,
            region_codes=body.criteria.region_codes,
            cities=body.criteria.cities,
        )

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

    return await _run_hunt(identity, body, lens_request)


async def _run_hunt(
    identity: Identity,
    body: "OrchestrateRequest",
    lens_request: LensRequest,
    region_codes: list[str] | None = None,
    cities: list[str] | None = None,
):
    """Select, create and charge — shared by the parsed and the confirmed path.

    Both must behave identically once criteria exist; keeping one body is what
    guarantees a clarified hunt and a one-shot hunt select from the pool the
    same way, rather than two code paths drifting apart."""
    lens = await _match_lens(identity.org_id, lens_request)
    regions = list(region_codes or [])
    # Already resolved against the pool by /orchestrate-clarify, so an empty
    # list here means "no town, or a town too thin to hold" -- not "nobody
    # looked". The unclarified path never sets it, which keeps a one-shot
    # /orchestrate nationwide exactly as before.
    towns = list(cities or [])

    pool = await get_pool()
    targets = [t.model_dump() for t in body.targets] if body.targets else []
    auto_selected = False
    pool_matches: int | None = None
    hunt_id = None

    async with pool.acquire() as conn, conn.transaction():
        # Serialized per org: see dispatch.lock_org_dispatch for why this
        # matters even for a single explicit-targets call (it still races
        # the worker's hunt-refill loop over the same org's candidate pool).
        await dispatch.lock_org_dispatch(conn, identity.org_id)
        if not targets:
            # Deterministic, ranked selection: the agent only classified
            # (region, NACE, count); companies come from the registry-fed
            # pool via dispatch.select_candidates. No LLM invents a company.
            targets = await dispatch.select_candidates(
                conn, identity.org_id, lens_request.region,
                lens_request.nace_prefixes, lens_request.target_count,
                signal_weights=lens["signal_weights"],
                regions=regions,
                required_signals=lens_request.required_signals,
                cities=towns,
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
            pool_matches = await dispatch.count_matching(
                conn, identity.org_id, lens_request.region,
                lens_request.nace_prefixes, regions=regions, cities=towns,
            )
            # The hunt contract: requested_count qualified leads. The worker
            # refills from the pool every time research settles short of it —
            # and refills must use the *same* targeting, so region codes and
            # requested signals are stored alongside the rest.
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
                    "region_codes": regions,
                    # Stored so the worker's refill narrows the same way the
                    # first selection did. A hunt that started in one town must
                    # not quietly go nationwide to top itself up.
                    "cities": towns,
                    "signals": lens_request.required_signals,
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
        pool_matches=pool_matches,
        credit_balance=balance,
    )


class StatsResponse(BaseModel):
    pool: dict
    awards: dict
    contacts: dict
    scheduler: list[dict]
    org: dict


@app.get("/stats", response_model=StatsResponse)
async def stats(identity: Identity = Depends(get_identity)):
    """What the system knows and whether the clock is still ticking.

    Pool figures are global because the company pool is shared; everything
    under `org` is scoped to the caller. Scheduler state comes through here
    rather than straight from the browser because scheduled_jobs is closed to
    every non-service role, and it should stay that way."""
    pool = await get_pool()

    companies = await pool.fetchrow(
        """select count(*) total,
                  count(*) filter (where website_url is not null) with_website,
                  count(*) filter (where nace_code is not null) with_nace,
                  count(*) filter (where source = 'ted_award') from_awards,
                  count(*) filter (where (raw->>'statement_count')::int >= 2)
                    with_statements,
                  count(*) filter (where municipality is not null) with_city,
                  -- Rows *created* in the last day, not rows touched. The
                  -- 0035 backfill re-upserts existing companies to fill in
                  -- their address, stamping updated_at on every one, so
                  -- "touched" would read six figures on a backfill night and
                  -- mean nothing about whether the pool is still growing.
                  count(*) filter (where created_at >= now() - interval '24 hours')
                    touched_today
           from companies"""
    )
    awards = await pool.fetchrow(
        """select count(*) total,
                  count(*) filter (where publication_date >= current_date - 7) last_week,
                  count(*) filter (where publication_date >= current_date - 30) last_month,
                  count(distinct winner_ico) winners,
                  max(publication_date)::text newest
           from procurement_awards"""
    )
    contacts = await pool.fetchrow(
        """select count(*) filter (where kind = 'email') emails,
                  count(*) filter (where kind = 'phone') phones,
                  count(*) filter (where kind = 'person') people
           from contacts"""
    )
    jobs = await pool.fetch(
        """select key, interval_seconds, last_status, last_error, runs,
                  last_duration_ms,
                  extract(epoch from (now() - last_run_at))::int seconds_ago,
                  extract(epoch from (
                    last_run_at + make_interval(secs => interval_seconds) - now()
                  ))::int seconds_until_due
           from scheduled_jobs order by key"""
    )
    org = await pool.fetchrow(
        """select
             (select count(*) from leads where org_id = $1) leads,
             (select count(*) from leads
               where org_id = $1 and priority_score > 0) scored_leads,
             (select count(*) from drafts d join leads l on l.id = d.lead_id
               where l.org_id = $1) drafts,
             (select count(*) from watches
               where org_id = $1 and status = 'active') active_watches,
             (select balance_credits from internal_wallets where org_id = $1)
               credits""",
        identity.org_id,
    )

    return StatsResponse(
        pool=dict(companies),
        awards=dict(awards),
        contacts=dict(contacts),
        scheduler=[dict(j) for j in jobs],
        org=dict(org),
    )


class WatchRequest(BaseModel):
    prompt: str = Field(min_length=3, max_length=2000)
    max_leads_per_day: int = Field(default=5, ge=1, le=25)


class WatchResponse(BaseModel):
    watch_id: str
    lens_name: str
    criteria: dict
    max_leads_per_day: int


@app.post("/watches", response_model=WatchResponse, status_code=201)
async def create_watch(
    body: WatchRequest,
    identity: Identity = Depends(require_credits("ai.orchestrator_parse")),
):
    """Turn a sentence into a standing instruction.

    Parsing costs the same credit a hunt's does, because it is the same call.
    Everything after that is spent by the scheduler, one triggered company at a
    time, under the watch's daily cap."""
    telemetry.bind(org_id=identity.org_id, purpose="orchestrator_parse")
    try:
        lens_request = await resolve_lens_request(body.prompt)
    except LLMNotConfigured:
        await credits.refund(identity.org_id, "ai.orchestrator_parse")
        raise HTTPException(
            status_code=503,
            detail={
                "error": "not_configured",
                "message": "Na orchestrátore nie je nastavený žiadny LLM poskytovateľ.",
            },
        )
    except Exception as exc:
        await credits.refund(identity.org_id, "ai.orchestrator_parse")
        log.exception("watch parse failed")
        raise HTTPException(status_code=502, detail={"error": "agent_failed"}) from exc

    lens = await _match_lens(identity.org_id, lens_request)
    criteria = {
        "region": lens_request.region,
        "nace_prefixes": lens_request.nace_prefixes,
    }
    pool = await get_pool()
    watch_id = await pool.fetchval(
        """insert into watches
             (org_id, lens_id, prompt, criteria, max_leads_per_day)
           values ($1, $2, $3, $4, $5)
           returning id""",
        identity.org_id, lens["id"], body.prompt, criteria,
        body.max_leads_per_day,
    )
    return WatchResponse(
        watch_id=str(watch_id),
        lens_name=lens["name"],
        criteria=criteria,
        max_leads_per_day=body.max_leads_per_day,
    )


class DraftEnqueuedResponse(BaseModel):
    draft_job_id: str
    status: str
    credit_balance: int


class CallPrepRequest(BaseModel):
    # What the caller personally noticed looking at the site or its socials --
    # not a measurement, and told to the model as exactly that. See
    # call_prep.py's module docstring for why this stays separate from
    # <source_data> rather than being folded into it.
    extra_context: str | None = None


class CallPrepResponse(BaseModel):
    bullets: list[str]
    follow_up_question: str | None
    credit_balance: int


@app.post(
    "/leads/{lead_id}/draft",
    response_model=DraftEnqueuedResponse,
    status_code=202,
)
async def draft_lead(
    lead_id: UUID,
    identity: Identity = Depends(get_identity),
):
    """Enqueue the 3-step chain for one lead and return immediately.

    Charges ai.draft_step_b + ai.validate_step_c once each at enqueue, so an
    out-of-credits organization is told now rather than after waiting in the
    model queue; the worker refunds both if the chain produces nothing.
    Internal retries stay on us, as before."""
    pool = await get_pool()
    lead = await pool.fetchrow(
        """select ld.id from leads ld
           where ld.id = $1 and ld.org_id = $2""",
        lead_id, identity.org_id,
    )
    if lead is None:
        raise HTTPException(status_code=404, detail={"error": "lead_not_found"})

    # One letter in flight per lead; a second click returns the first job
    # instead of buying a duplicate.
    existing = await pool.fetchval(
        """select id from draft_jobs
           where lead_id = $1 and status in ('queued', 'running')""",
        lead_id,
    )
    if existing is not None:
        balance = await pool.fetchval(
            "select balance_credits from internal_wallets where org_id = $1",
            identity.org_id,
        )
        return DraftEnqueuedResponse(
            draft_job_id=str(existing), status="queued", credit_balance=balance
        )

    job_id = await pool.fetchval(
        """insert into draft_jobs (org_id, lead_id) values ($1, $2)
           returning id""",
        identity.org_id, lead_id,
    )
    charged: list[str] = []
    try:
        for action in ("ai.draft_step_b", "ai.validate_step_c"):
            await credits.deduct(identity.org_id, action, "lead", lead_id)
            charged.append(action)
    except credits.InsufficientCredits:
        for action in charged:
            await credits.refund(identity.org_id, action, "lead", lead_id)
        await pool.execute("delete from draft_jobs where id = $1", job_id)
        raise HTTPException(
            status_code=402,
            detail={
                "error": "insufficient_credits",
                "message": "Your organization is out of Hunter Credits.",
            },
        )
    await pool.execute(
        "update draft_jobs set credits_deducted = true where id = $1", job_id
    )

    balance = await pool.fetchval(
        "select balance_credits from internal_wallets where org_id = $1",
        identity.org_id,
    )
    return DraftEnqueuedResponse(
        draft_job_id=str(job_id), status="queued", credit_balance=balance
    )


@app.post("/companies/{company_id}/call-prep", response_model=CallPrepResponse)
async def call_prep_route(
    company_id: UUID,
    body: CallPrepRequest,
    identity: Identity = Depends(require_credits("ai.call_prep")),
):
    """Two to four grounded talking points for a company already in the
    pool, and an optional question inviting the caller's own observation.

    Synchronous rather than queued, unlike /leads/{id}/draft: this is one
    "fast"-role call producing a handful of short sentences, not the 3-step
    chain, so there is nothing worth a background job here. Companies are
    shared across the whole product rather than owned per organization (like
    next_call and search_companies), so no org-scoped existence check beyond
    the credit charge itself."""
    result = await call_prep.suggest_bullets(str(company_id), body.extra_context)
    if result is None:
        await credits.refund(identity.org_id, "ai.call_prep")
        raise HTTPException(status_code=404, detail={"error": "company_not_found"})

    pool = await get_pool()
    balance = await pool.fetchval(
        "select balance_credits from internal_wallets where org_id = $1",
        identity.org_id,
    )
    return CallPrepResponse(
        bullets=result["bullets"],
        follow_up_question=result["follow_up_question"],
        credit_balance=balance,
    )
