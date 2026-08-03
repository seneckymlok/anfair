# Anfair

Universal B2B lead generation and outreach engine. A user describes who they're looking for in
plain language; Anfair figures out which data sources to check ("Dynamic Lenses"), pulls only real
facts, drafts outreach that cannot contain invented facts (a 3-step anti-hallucination chain), and
meters every action against an internal credit wallet.

A separate, permanent product from STP OS. Shares no runtime or database with it.

## Read this first

- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — the stack, the repo layout, the locked
  decisions, and what's been verified against a real running database so far.
- [`docs/DYNAMIC_LENSES.md`](docs/DYNAMIC_LENSES.md) — the Lens model, the Orchestrator Agent, the
  scraper registry, and the full pilot Lens (Performance & Growth) spec.
- [`docs/RAG_PIPELINE.md`](docs/RAG_PIPELINE.md) — the exact 3-step anti-hallucination chain:
  prompts, schema, retry and fallback logic.
- [`docs/BILLING.md`](docs/BILLING.md) — the credit system: schema, cost table, atomic
  deduct/refund, the FastAPI middleware, and what's stubbed until a real Stripe account exists.

## Local development

```bash
# Requirements: Docker runtime (colima works), Supabase CLI
supabase start   # local stack on ports 54331-54339, shifted from Supabase's defaults so it
                 # runs alongside STP OS's own local stack (54321-54329) without colliding
supabase db reset  # replays every migration from empty; this is how the schema gets verified
```

`apps/web` (Next.js) and `services/orchestrator` (FastAPI) are not scaffolded yet — the schema and
subsystem design in `docs/` is deliberately precise enough to build both against without
re-deciding anything mid-build.
