# Anfair — Architecture

Anfair is a universal B2B lead generation and outreach engine. A user describes who they are
looking for in plain language; Anfair figures out which data sources to check, pulls only real
facts, drafts an outreach message that cannot contain invented facts, and charges the user's
account a predictable number of credits for the work done.

Anfair is a separate, permanent product from STP OS. STP OS keeps running exactly as it is for
Free STP's internal use as a web-agency-specific Hunter. Anfair inherits ideas and patterns from
STP OS (the registry-ingest approach, the RLS-per-organization tenancy model, the website grading
logic) but shares no runtime, no database, and no live data with it. This repository starts empty.

## Locked decisions (do not re-litigate these without a new explicit ask)

1. **Backend: hybrid.** Next.js owns the frontend, auth, and the AI assistant/RAG layer. A
   dedicated Python/FastAPI service owns async scraping and orchestration, where Python's ecosystem
   (Playwright, BeautifulSoup, async task handling) earns its keep. Two runtimes, one clean boundary.
2. **Relationship to STP OS: none at runtime.** Two permanent, separate products.
3. **LLM provider: a thin port, two adapters.** Every model call goes through
   `services/orchestrator/app/llm.py`, which exposes exactly two operations — free text, and
   schema-forced JSON — under two model roles ("draft" writes, "fast" classifies/validates).
   Gemini and Claude are the adapters; whichever API key is set picks the provider
   (`ANFAIR_LLM_PROVIDER` overrides). No LangChain, no framework: the port stays ~200 lines
   because the product only makes those two shapes of call. Defaults: `gemini-3.7-flash` /
   `gemini-3.1-flash-lite` on Gemini, `claude-opus-4-8` / `claude-haiku-4-5` on Claude.
   *(Supersedes the original "Claude only" decision, 2026-08-02: development runs on the Gemini
   free tier until there is budget for API credits; the port is what makes that reversible with
   one env var.)*
4. **Task infrastructure: a lightweight serverless queue**, not Celery+Redis. A Postgres-backed job
   table (`scrape_jobs`) polled by FastAPI worker processes, or Trigger.dev if a hosted queue is
   preferred later. No Redis to operate at this stage.
5. **Pilot lens: Performance & Growth.** Targets performance/PPC agencies as Anfair's paying
   customers. Detailed in `DYNAMIC_LENSES.md`.
6. **Billing: schema and logic built for real now, Stripe itself stubbed.** The credit ledger,
   wallet balance, and cost table are fully functional and testable. The Stripe webhook handler
   exists as a typed stub with the exact TODO left in the code, not built against a real account yet.

## Repository layout

```
anfair/
  apps/
    web/                  Next.js app: auth, org/tenant UI, the Lens builder UI, AI assistant chat,
                           lead review/outreach UI. Talks to Supabase directly for reads/writes that
                           don't need heavy compute, and to services/orchestrator for anything that
                           triggers scraping or the RAG drafting chain.
  services/
    orchestrator/          FastAPI service. Owns: the Orchestrator Agent (NL prompt -> lens
                           parameters), the scraper registry and job dispatch, the 3-step RAG
                           pipeline, and the credit-check middleware. Talks to the same Supabase
                           Postgres as apps/web, using the service role for writes that must bypass
                           RLS (e.g. writing scrape results) and the user's JWT for anything that
                           should stay RLS-scoped.
  supabase/
    migrations/            One core schema, shared by both apps. Numbered, sequential, applied with
                           the Supabase CLI exactly like STP OS's migrations.
  docs/
    ARCHITECTURE.md         This file.
    DYNAMIC_LENSES.md       The Lens model, the Orchestrator Agent, the scraper registry, and the
                           full Performance & Growth Lens spec.
    RAG_PIPELINE.md         The exact 3-step anti-hallucination chain: prompts, schema, retry logic.
    BILLING.md              The credit system schema, the cost table, the middleware, the Stripe stub.
```

`apps/web` and `services/orchestrator` are not scaffolded yet. This first pass is schema and
subsystem design, precise enough to scaffold both codebases against without re-deciding anything
mid-build. See the end of `BILLING.md` for what happens next.

## Verified, not just designed

Every migration in `supabase/migrations/` has actually been applied against a local Supabase
instance (project id `anfair`, ports shifted +10 from Supabase's defaults so it runs alongside STP
OS's own local stack without colliding: API 54331, DB 54332, Studio 54333). `supabase db reset`
replays all 8 migrations cleanly from empty. Verified end to end through the real REST API, not
just read back in SQL: organization creation and its owner-membership bootstrap, wallet
auto-provisioning on org creation, credit deduction and refund (including the atomic,
no-partial-deduction behavior on insufficient balance), and full cross-organization isolation (a
second org's user can neither read nor write another org's wallet, ledger, or credit functions).

One real bug was caught and fixed in the process, not merely avoided by luck: a plain
`insert into organizations (...) returning id`, run as the authenticated user, 403s for a genuinely
new signup. Postgres RLS applies the SELECT policy's USING clause to rows returned by
`INSERT ... RETURNING`, not only the INSERT policy's WITH CHECK, and a brand-new organization has
no membership row yet, so `org_select`'s visibility check can never pass for it in the same
statement. The fix, in `0008_org_bootstrap_fix.sql`: a `security definer` function,
`create_organization(name, slug)`, that inserts the organization and its owner membership row
inside one function call and returns only a scalar uuid, never a table row — which is what
`apps/web`'s signup flow calls, not a raw insert. This exact bug also exists, unfixed, in STP OS's
onboarding flow, flagged separately since that is a different, already-shipped codebase.

## Data flow, end to end

```
user types a prompt in apps/web
  -> POST /orchestrate (services/orchestrator)
  -> Orchestrator Agent (fast model, structured output) resolves { persona, region, industry, signals }
  -> a hunts row records the goal: "requested_count qualified leads"
  -> ranked selection from the company pool (known website first, then filers, then unknowns;
     optionally narrowed to a region or a town -- see docs/POOL.md)
  -> scraper registry lookup: only scrapers matching persona + signals are selected
  -> jobs written to scrape_jobs, credits pre-checked and reserved per job
  -> workers execute jobs (registry pulls, website discovery, grading, ad-pixel detection)
  -> a verified website enqueues the web scrapers that were waiting on it
  -> when a lead settles, the hunt refills from the pool if it is still short of the goal
  -> raw facts land in extraction_facts (Step A of the RAG chain, code only, no LLM)

user asks for a letter on a lead
  -> POST /leads/{id}/draft charges and enqueues a draft_jobs row, returns 202
  -> Step B (draft model) writes from extraction_facts only, plus the org's sender identity
  -> Step C (fast model) validates the body against extraction_facts; on failure, retries with the
     unsupported claims named explicitly, up to 2 times, then falls back to a template-only send
  -> the signature is appended by code from organization settings, never generated
  -> validated drafts and lead records appear in apps/web for review and outreach
```

Every step that costs money (a scraper run, a draft-model call, a fast-model call) is metered through the
credit middleware described in `BILLING.md` before it executes, not after. Every model call is also
recorded in `llm_calls` (model, tokens, latency, errors) so cost per lead and provider throttling are
observable rather than inferred.
