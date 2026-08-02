# The anti-hallucination 3-step chain

Three nodes, each with a narrow job, so no single call is responsible for both knowing facts and
writing good prose. Step A never touches an LLM at all — that is the actual guardrail, not a prompt.

> Model names below (`claude-opus-4-8`, `claude-haiku-4-5`) are the design-time originals. Since
> the provider port landed (`services/orchestrator/app/llm.py`, ARCHITECTURE.md decision 3), Step B
> runs on the provider's "draft" model and Step C on its "fast" model — Gemini by default today.
> The chain's logic is unchanged.

## Schema

```sql
create table public.extraction_facts (
  id          uuid primary key default gen_random_uuid(),
  lead_id     uuid not null references public.leads(id) on delete cascade,
  facts       jsonb not null,          -- the only source of truth Step B is allowed to read from
  source_urls text[] not null default '{}',
  extracted_at timestamptz not null default now()
);

create table public.drafts (
  id             uuid primary key default gen_random_uuid(),
  lead_id        uuid not null references public.leads(id) on delete cascade,
  facts_id       uuid not null references public.extraction_facts(id),
  attempt_number int not null default 1,
  draft_text     text not null,
  model          text not null default 'claude-opus-4-8',
  created_at     timestamptz not null default now()
);

create type public.validation_result as enum ('valid', 'invalid', 'error');

create table public.draft_validations (
  id                 uuid primary key default gen_random_uuid(),
  draft_id           uuid not null references public.drafts(id) on delete cascade,
  result             public.validation_result not null,
  unsupported_claims jsonb not null default '[]',
  model              text not null default 'claude-haiku-4-5',
  created_at         timestamptz not null default now()
);
```

## Step A — Extraction (code only, no LLM)

Pulls raw facts from ARES/RPO/registeruz.sk and Google Places, plus this Lens's own scraper
results (financial growth numbers, ad-pixel detection evidence, technical grading), and writes them
as a single flat JSON document. Nothing here is generated; every field traces to a specific API
response or regex match, and `source_urls` records exactly where each fact came from.

```json
{
  "company_name": "Nordic Interiors s.r.o.",
  "ico": "12345678",
  "legal_form": "s.r.o.",
  "revenue_previous_year": 420000,
  "revenue_current_year": 512000,
  "revenue_growth_pct": 21.9,
  "ad_platforms_detected": ["google_ads"],
  "google_ads_conversion_id": "AW-123456789",
  "website_url": "https://nordicinteriors.sk",
  "mobile_lighthouse_score": 34,
  "https_enabled": true,
  "footer_copyright_year": 2021
}
```

## Step B — Drafting

`claude-opus-4-8`, no thinking needed (this is a bounded writing task, not a reasoning task), low
`max_tokens` since it's one short email. The system prompt is deliberately absolute, not polite:

```
You are drafting a single, short cold outreach email on behalf of a marketing agency.

You may state a fact in this email ONLY if it appears explicitly in the JSON below, or is a
direct arithmetic result of numbers that appear in it (for example, you may say revenue grew by
21.9% only because both revenue_previous_year and revenue_current_year are present and that
percentage is their exact computed difference).

If a detail would make the email better but is not in the JSON, do not include it, do not imply
it, and do not hedge around it with vague language that suggests you know it anyway ("your
industry is booming", "companies like yours"). Write only from what is here.

FACTS:
{facts_json}

{lens_specific_instructions}

Output only the email body. No subject line, no explanation of what you did.
```

`{lens_specific_instructions}` is the Lens's `prompt_template` field — for Performance & Growth,
this is where "name the ad channel and the concrete Lighthouse number" lives, per
`DYNAMIC_LENSES.md`.

## Step C — Review and validation

`claude-haiku-4-5`, structured tool output so the result is machine-parseable, not prose to regex
against. Cheap and fast on purpose: this call only has to compare two texts, not reason from
scratch.

```
You are a fact-checker, not a writer. You will be given a JSON of verified facts and a drafted
email. List every factual claim the email makes (a number, a name, a date, an event). For each
claim, decide:

- SUPPORTED: it appears verbatim in the JSON.
- COMPUTABLE: it is a direct arithmetic result of numbers present in the JSON (show the
  computation).
- UNSUPPORTED: neither of the above.

If any claim is UNSUPPORTED, the draft is invalid. Do not rewrite the email yourself.
```

Called with a forced tool (`report_validation`) whose schema is:

```json
{
  "valid": "boolean",
  "unsupported_claims": ["string"]
}
```

## Retry and fallback

```python
MAX_ATTEMPTS = 2

async def draft_with_validation(lead_id: str, facts: dict, lens: Lens) -> Draft:
    unsupported: list[str] = []
    for attempt in range(1, MAX_ATTEMPTS + 1):
        draft_text = await step_b_draft(facts, lens, avoid_claims=unsupported)
        draft = await save_draft(lead_id, facts, draft_text, attempt)

        validation = await step_c_validate(facts, draft_text)
        await save_validation(draft.id, validation)

        if validation.valid:
            return draft
        unsupported = validation.unsupported_claims

    # Two failed attempts in a row: do not ship a possibly-hallucinated email.
    # Fall back to a template that only interpolates raw fields from `facts`,
    # with no free-text generation at all, and flag the lead for manual review.
    return await template_only_fallback(lead_id, facts, lens)
```

On the second failed attempt, `unsupported_claims` from the first attempt is passed back into Step
B's system prompt as an explicit "do not repeat these claims" list, so the retry is informed, not
blind. If that also fails, Anfair never sends an AI-drafted email for that lead — it falls back to
a deterministic, fact-interpolated template and marks the lead `needs_manual_review`, which is
strictly safer than shipping a third, still-unvalidated attempt.
