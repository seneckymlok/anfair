# Dynamic Lenses

A **Lens** is a named, reusable configuration: which persona it serves, which scrapers it runs,
how it scores a lead, and how it drafts outreach. Turning on a new market is choosing or writing a
new Lens, never touching the core pipeline.

## Schema

```sql
create type public.persona as enum
  ('web_agency', 'performance_marketer', 'headhunter', 'b2b_real_estate', 'saas_sales', 'custom');

create table public.lenses (
  id              uuid primary key default gen_random_uuid(),
  org_id          uuid references public.organizations(id) on delete cascade, -- null = system-provided
  name            text not null,
  persona         public.persona not null,
  description     text,
  region_default  text,                         -- e.g. 'SK', 'CZ'
  scraper_keys    text[] not null,               -- keys into scraper_registry, this Lens's active set
  signal_weights  jsonb not null default '{}',   -- { "financial_growth": 40, "ad_spend": 35, "tech_failure": 25 }
  priority_threshold int not null default 70,    -- score >= this flips the lead's priority flag
  prompt_template text not null,                 -- Step B drafting instructions specific to this Lens
  created_at      timestamptz not null default now()
);

-- The full catalog of everything Anfair can run. The Orchestrator Agent only ever selects from
-- here; it never invents a scraper key.
create table public.scraper_registry (
  key                 text primary key,           -- e.g. 'financial_growth', 'ad_pixel_detect'
  name                text not null,
  description         text not null,
  applicable_personas public.persona[] not null,
  credit_cost         int not null,               -- see BILLING.md
  output_schema       jsonb not null,              -- JSON Schema the scraper's result must satisfy
  created_at          timestamptz not null default now()
);
```

`scraper_registry` rows are seeded by migration, not created at runtime. Adding a new data source
means adding one row here plus the worker code that implements it; nothing about the Orchestrator
Agent, the Lens schema, or the RAG pipeline changes.

## The Orchestrator Agent

Its only job is classification and routing: turn a natural-language prompt into a structured job
spec, never generate facts. That keeps hallucination risk out of this step entirely, so it runs on
the provider's "fast" model (see `app/llm.py`; `claude-haiku-4-5` in this design-time sketch) with
a strict tool schema, not free text.

```python
# services/orchestrator/agent.py
from anthropic import Anthropic
from pydantic import BaseModel

class LensRequest(BaseModel):
    persona: str          # must be one of the persona enum values
    region: str            # ISO country/region code, e.g. "SK"
    industry_keywords: list[str]
    required_signals: list[str]   # e.g. ["financial_growth", "ad_spend", "tech_failure"]

ORCHESTRATOR_SYSTEM = """You classify a lead-generation request into a structured spec.
You do not look up any facts and you do not draft anything. You only choose values from the
enums and signal names given to you. If the user's request doesn't clearly map to a known
persona, choose "custom" and put their intent into industry_keywords."""

def resolve_lens_request(client: Anthropic, prompt: str) -> LensRequest:
    result = client.messages.create(
        model="claude-haiku-4-5",
        max_tokens=512,
        system=ORCHESTRATOR_SYSTEM,
        messages=[{"role": "user", "content": prompt}],
        tools=[{
            "name": "resolve_lens",
            "description": "Return the structured lens request for this prompt.",
            "input_schema": LensRequest.model_json_schema(),
        }],
        tool_choice={"type": "tool", "name": "resolve_lens"},
    )
    tool_use = next(b for b in result.content if b.type == "tool_use")
    return LensRequest.model_validate(tool_use.input)
```

Given the resolved `LensRequest`, the orchestrator looks up the best-matching `lenses` row (or the
org's saved custom Lens), takes its `scraper_keys`, and enqueues exactly those jobs — never the
full scraper catalog. This is the literal implementation of "don't run Lighthouse for a headhunter."

```python
def dispatch_jobs(lens: Lens, companies: list[Company]) -> list[ScrapeJob]:
    jobs = []
    for company in companies:
        for scraper_key in lens.scraper_keys:
            jobs.append(ScrapeJob(company_id=company.id, scraper_key=scraper_key, lens_id=lens.id))
    return jobs  # credit-checked and inserted into scrape_jobs by the caller, see BILLING.md
```

## Pilot Lens: Performance & Growth

Targets performance-marketing and PPC agencies as Anfair's customers. The insight: a company that
is (a) financially healthy and growing, (b) actively spending money on paid acquisition, and
(c) sending that paid traffic to a technically broken landing page, is burning cash in a way its
own performance agency can be shown, concretely, on a call.

This Lens needs exactly one scraper that doesn't already exist in any Hunter-style system: ad-pixel
detection. Everything else (registry financial filtering, website technical grading) is the same
class of work Hunter already does for the web-agency persona, just re-scored.

### Signals and thresholds

| Signal | Source | Scraper key | Pass condition |
| --- | --- | --- | --- |
| Financial health | ARES (CZ) / RPO + registeruz.sk (SK) | `financial_growth` | Active status (not terminated), legal form `s.r.o.` or `a.s.` (excludes shell companies and HOAs, same filter Hunter already applies), revenue growth ≥ 15% year over year from the last two filed statements |
| Active ad spend | Homepage HTML, already fetched by the website checker | `ad_pixel_detect` | Detects a Google Ads conversion tag (`gtag(` + an `AW-` prefixed ID) or a Meta Pixel (`fbq(` init call, or a script tag loading `connect.facebook.net/*/fbevents.js`) |
| Technical failure | Same website checker Hunter already runs | `tech_failure_grade` | Any of: mobile Lighthouse performance score < 50, missing HTTPS, tech stack fingerprint older than 3 years, or a footer copyright year more than 2 years stale |

### Scoring

```sql
-- lens.signal_weights for this Lens: {"financial_growth": 40, "ad_spend": 35, "tech_failure": 25}
-- a lead's score is the sum of weights for every signal that passed; priority_threshold = 70

update leads set
  priority_score = (
    case when financial_growth_passed then 40 else 0 end +
    case when ad_spend_detected       then 35 else 0 end +
    case when tech_failure_detected   then 25 else 0 end
  ),
  priority_flag = case
    when priority_score >= 70 then 'HIGH_PRIORITY_WASTE'
    else null
  end
where id = :lead_id;
```

A lead needs financial health plus at least one of the other two signals to clear the 70 threshold
(40 + 35, or 40 + 25 with a partial technical score does not always clear it, by design — financial
health alone is never enough to flag a lead; that would just be Hunter's original web-agency logic
wearing a new label).

### Step B drafting angle for this Lens

The `prompt_template` for this Lens tells Opus, in addition to the universal anti-hallucination
rules in `RAG_PIPELINE.md`, to frame the draft around the specific waste: name the ad channel
detected, and if a Lighthouse score or an HTTPS/tech-stack finding is present in the facts JSON,
reference the concrete number, never a vague "your site could be faster."
