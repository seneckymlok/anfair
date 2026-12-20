# Anfair

B2B lead generation for Slovak and Czech companies. You describe who you want to reach in plain language. Anfair works out which public sources to check, collects only facts it can trace back to a source, and writes a first message that is checked against those facts before you see it.

Not launched yet. The core runs end to end against a real database.

## How it works

1. **The prompt becomes a hunt.** A fast model turns "small e-shops in Bratislava that lost a public tender this year" into structured parameters: persona, region, industry, signals.
2. **Only the relevant scrapers run.** A scraper registry picks the jobs that match the signals: business registry lookups, website discovery, technical grading of the site, ad pixel detection, public procurement awards, financial growth. Jobs go to a Postgres queue and Python workers pick them up.
3. **Facts first, words second.** Step A collects facts in code, with no model involved. Step B writes the message from those facts only. Step C checks every claim in the draft against the facts. A draft with an unsupported claim is rewritten with the claim named, up to twice, then falls back to a template. The signature is added by code, never generated.
4. **Every paid step is metered before it runs.** Each scraper run and model call reserves credits from the organization's wallet, and every model call is logged with tokens, latency and errors.

## Things worth looking at

- **The fact checker has its own eval.** `services/orchestrator/evals` holds fixture pairs of facts and drafts, including failures seen in real runs: an invented currency, a made-up award, a claim that contradicts a measured value. It reports how many planted lies get caught and how often a correct draft is rejected by mistake.
- **A real RLS bug, found and fixed.** `insert ... returning` on a new organization failed for a fresh signup, because Postgres applies the SELECT policy to rows returned by an INSERT, and the new organization has no membership row yet. The fix is a `security definer` function that creates the organization and its owner membership in one call (`supabase/migrations/0008_org_bootstrap_fix.sql`).
- **Tenant isolation is tested through the REST API**, not only in SQL: a user of one organization can't read or write another organization's wallet, ledger or leads.

## Stack

- `apps/web`: Next.js 16, React 19, TypeScript, Tailwind CSS 4, Supabase Auth
- `services/orchestrator`: Python, FastAPI, Playwright, async workers, deployed on Fly.io
- `supabase/`: Postgres with row-level security per organization, 56 numbered migrations
- Models: Claude for drafting, a fast Claude model for parsing and fact checking

## Docs

- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md): stack, repo layout, data flow, what has been verified
- [`docs/DYNAMIC_LENSES.md`](docs/DYNAMIC_LENSES.md): lenses, the orchestrator agent, the scraper registry
- [`docs/RAG_PIPELINE.md`](docs/RAG_PIPELINE.md): the three-step chain, prompts, retries and fallback
- [`docs/BILLING.md`](docs/BILLING.md): credits, atomic deduct and refund, the metering middleware
- [`docs/POOL.md`](docs/POOL.md): how companies are ranked and picked for a hunt

## Run it locally

Needs Docker, the Supabase CLI, Node and Python.

```bash
supabase start        # local stack on ports 54331 to 54339
supabase db reset     # replays every migration from empty

cd services/orchestrator
cp .env.example .env
pip install -r requirements.txt
pytest

cd ../../apps/web
npm install
npm run dev
```

Built by [Filip Hegedűs](https://www.filiphegedus.com).
