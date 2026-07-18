"""The anti-hallucination 3-step chain from docs/RAG_PIPELINE.md.

Step A (assemble_facts) is deliberately LLM-free: every field is copied from a
company row or a succeeded scrape job result, each of which traces to a
specific registry response or regex match. That, not any prompt, is the
guardrail Steps B and C build on.

Step B drafts with claude-opus-4-8 (bounded writing task — no thinking, low
max_tokens). Step C fact-checks with claude-haiku-4-5 through a forced strict
tool so the verdict is machine-parseable. Two failed validations in a row fall
back to a deterministic template and mark the lead needs_manual_review; a
third unvalidated LLM attempt is never shipped.

Billing note: one /draft request charges ai.draft_step_b + ai.validate_step_c
exactly once each, no matter how many internal attempts the retry loop makes.
A forced rewrite is Anfair's quality cost, not the user's.
"""

import json
import logging
from dataclasses import dataclass

from anthropic import AsyncAnthropic

from .config import get_settings
from .db import get_pool

log = logging.getLogger("anfair.rag")

DRAFT_MODEL = "claude-opus-4-8"
VALIDATE_MODEL = "claude-haiku-4-5"
MAX_ATTEMPTS = 2

STEP_B_SYSTEM = """You are drafting a single, short cold outreach email on behalf of a marketing agency.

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

Output only the email body. No subject line, no explanation of what you did."""

STEP_C_SYSTEM = """You are a fact-checker, not a writer. You will be given a JSON of verified facts and a drafted
email. List every factual claim the email makes (a number, a name, a date, an event). For each
claim, decide:

- SUPPORTED: it appears verbatim in the JSON.
- COMPUTABLE: it is a direct arithmetic result of numbers present in the JSON (show the
  computation).
- UNSUPPORTED: neither of the above.

If any claim is UNSUPPORTED, the draft is invalid. Do not rewrite the email yourself."""

_VALIDATION_TOOL = {
    "name": "report_validation",
    "description": "Report whether the draft only states supported or computable facts.",
    "strict": True,
    "input_schema": {
        "type": "object",
        "additionalProperties": False,
        "required": ["valid", "unsupported_claims"],
        "properties": {
            "valid": {"type": "boolean"},
            "unsupported_claims": {"type": "array", "items": {"type": "string"}},
        },
    },
}

# Registry URLs recorded as fact provenance in extraction_facts.source_urls.
_REGISTRY_URLS = {
    "SK": "https://api.statistics.sk/rpo/v1",
    "CZ": "https://ares.gov.cz/ekonomicke-subjekty-v-be/rest/ekonomicke-subjekty",
}


class RagNotConfigured(Exception):
    """No Anthropic API key; routes turn this into a 503."""


@dataclass
class DraftOutcome:
    draft_id: str
    draft_text: str
    valid: bool
    attempts: int
    fallback_used: bool
    unsupported_claims: list[str]
    facts: dict


def _client() -> AsyncAnthropic:
    settings = get_settings()
    if not settings.anthropic_api_key:
        raise RagNotConfigured()
    return AsyncAnthropic(api_key=settings.anthropic_api_key)


# ---------------------------------------------------------------- Step A ----

async def assemble_facts(lead_id) -> tuple[str, dict, list[str]]:
    """Code-only fact extraction: company row + latest succeeded job result per
    scraper, flattened into one JSON document and persisted to extraction_facts.
    Returns (facts_id, facts, source_urls)."""
    pool = await get_pool()
    company = await pool.fetchrow(
        """select c.name, c.ico, c.country
           from leads ld join companies c on c.id = ld.company_id
           where ld.id = $1""",
        lead_id,
    )
    if company is None:
        raise ValueError(f"lead {lead_id} not found")

    rows = await pool.fetch(
        """select distinct on (scraper_key) scraper_key, params, result
           from scrape_jobs
           where lead_id = $1 and status = 'succeeded' and result is not null
           order by scraper_key, finished_at desc""",
        lead_id,
    )
    results = {r["scraper_key"]: r for r in rows}

    facts: dict = {"ico": company["ico"], "country": company["country"]}
    # A placeholder company name (dispatcher uses the ICO when no name was
    # given) is not a fact worth drafting around.
    if company["name"] and company["name"] != company["ico"]:
        facts["company_name"] = company["name"]

    source_urls: list[str] = []
    registry_url = _REGISTRY_URLS.get(company["country"])
    if registry_url:
        source_urls.append(registry_url)

    if "registry_lookup" in results:
        reg = results["registry_lookup"]["result"]
        for key in ("legal_form", "active", "nace_code", "established_on"):
            if reg.get(key) is not None:
                facts[key] = reg[key]

    if "financial_growth" in results:
        fin = results["financial_growth"]["result"]
        for key in (
            "revenue_previous_year", "revenue_current_year",
            "revenue_growth_pct", "period",
        ):
            if fin.get(key) is not None:
                facts[key] = fin[key]
        source_urls.append("https://www.registeruz.sk/cruz-public/api")

    if "ad_pixel_detect" in results:
        pix = results["ad_pixel_detect"]["result"]
        if pix.get("ad_platforms_detected"):
            facts["ad_platforms_detected"] = pix["ad_platforms_detected"]
        for key in ("google_ads_conversion_id", "meta_pixel_id"):
            if pix.get(key):
                facts[key] = pix[key]
        url = (results["ad_pixel_detect"]["params"] or {}).get("url")
        if url:
            facts["website_url"] = url
            source_urls.append(url)

    if "tech_failure_grade" in results:
        tech = results["tech_failure_grade"]["result"]
        for key in (
            "mobile_lighthouse_score", "https_enabled",
            "footer_copyright_year", "tech_stack",
        ):
            if tech.get(key) is not None:
                facts[key] = tech[key]
        url = (results["tech_failure_grade"]["params"] or {}).get("url")
        if url and "website_url" not in facts:
            facts["website_url"] = url
            source_urls.append(url)

    facts_id = await pool.fetchval(
        """insert into extraction_facts (lead_id, facts, source_urls)
           values ($1, $2, $3) returning id""",
        lead_id, facts, source_urls,
    )
    return str(facts_id), facts, source_urls


# ---------------------------------------------------------------- Step B ----

async def step_b_draft(
    facts: dict, lens_instructions: str, avoid_claims: list[str]
) -> str:
    system = STEP_B_SYSTEM.format(
        facts_json=json.dumps(facts, ensure_ascii=False, indent=2),
        lens_specific_instructions=lens_instructions,
    )
    if avoid_claims:
        system += (
            "\n\nA previous attempt was rejected for stating these unsupported "
            "claims. Do not repeat them or anything like them:\n"
            + "\n".join(f"- {claim}" for claim in avoid_claims)
        )
    response = await _client().messages.create(
        model=DRAFT_MODEL,
        max_tokens=1024,
        system=system,
        messages=[{"role": "user", "content": "Write the outreach email now."}],
    )
    return "".join(
        block.text for block in response.content if block.type == "text"
    ).strip()


# ---------------------------------------------------------------- Step C ----

async def step_c_validate(facts: dict, draft_text: str) -> tuple[bool, list[str]]:
    response = await _client().messages.create(
        model=VALIDATE_MODEL,
        max_tokens=1024,
        system=STEP_C_SYSTEM,
        messages=[
            {
                "role": "user",
                "content": (
                    "VERIFIED FACTS:\n"
                    + json.dumps(facts, ensure_ascii=False, indent=2)
                    + "\n\nDRAFTED EMAIL:\n"
                    + draft_text
                ),
            }
        ],
        tools=[_VALIDATION_TOOL],
        tool_choice={"type": "tool", "name": "report_validation"},
    )
    tool_use = next(block for block in response.content if block.type == "tool_use")
    return bool(tool_use.input["valid"]), list(tool_use.input["unsupported_claims"])


# ------------------------------------------------------------- Fallback ----

def template_only_fallback(facts: dict) -> str:
    """Deterministic, fact-interpolated email: no free-text generation at all.
    Ships only what Step A verified; reads flat but can never hallucinate."""
    name = facts.get("company_name", "your company")
    lines = [f"Hello,", "", f"I looked at {name} and noticed a few concrete things:"]
    if facts.get("revenue_growth_pct") is not None:
        lines.append(
            f"- Revenue grew {facts['revenue_growth_pct']}% year over year "
            f"({facts.get('revenue_previous_year')} -> {facts.get('revenue_current_year')} EUR)."
        )
    if facts.get("ad_platforms_detected"):
        lines.append(
            "- Your website is running active ad tracking for: "
            + ", ".join(facts["ad_platforms_detected"]) + "."
        )
    if facts.get("mobile_lighthouse_score") is not None:
        lines.append(
            f"- Your mobile performance score is {facts['mobile_lighthouse_score']}/100."
        )
    if facts.get("https_enabled") is False:
        lines.append("- Your website does not serve valid HTTPS.")
    if facts.get("footer_copyright_year") is not None:
        lines.append(
            f"- The site footer still says {facts['footer_copyright_year']}."
        )
    lines += [
        "",
        "If any of this is worth a short call, I'm happy to walk through the details.",
    ]
    return "\n".join(lines)


# ------------------------------------------------------- Orchestration ----

async def draft_with_validation(lead_id, lens_instructions: str) -> DraftOutcome:
    """The retry loop from docs/RAG_PIPELINE.md: draft -> validate, at most
    MAX_ATTEMPTS times; then the deterministic fallback + needs_manual_review."""
    pool = await get_pool()
    facts_id, facts, _ = await assemble_facts(lead_id)

    unsupported: list[str] = []
    for attempt in range(1, MAX_ATTEMPTS + 1):
        draft_text = await step_b_draft(facts, lens_instructions, unsupported)
        draft_id = await pool.fetchval(
            """insert into drafts (lead_id, facts_id, attempt_number, draft_text, model)
               values ($1, $2, $3, $4, $5) returning id""",
            lead_id, facts_id, attempt, draft_text, DRAFT_MODEL,
        )

        try:
            valid, unsupported = await step_c_validate(facts, draft_text)
            result = "valid" if valid else "invalid"
        except Exception:
            log.exception("step C errored for draft %s", draft_id)
            valid, unsupported, result = False, [], "error"

        await pool.execute(
            """insert into draft_validations (draft_id, result, unsupported_claims, model)
               values ($1, $2, $3, $4)""",
            draft_id, result, unsupported, VALIDATE_MODEL,
        )

        if valid:
            return DraftOutcome(
                draft_id=str(draft_id), draft_text=draft_text, valid=True,
                attempts=attempt, fallback_used=False, unsupported_claims=[],
                facts=facts,
            )

    # Never ship a third unvalidated attempt.
    fallback_text = template_only_fallback(facts)
    draft_id = await pool.fetchval(
        """insert into drafts (lead_id, facts_id, attempt_number, draft_text, model)
           values ($1, $2, $3, $4, 'template_fallback') returning id""",
        lead_id, facts_id, MAX_ATTEMPTS + 1, fallback_text,
    )
    await pool.execute(
        "update leads set status = 'needs_manual_review', updated_at = now() where id = $1",
        lead_id,
    )
    return DraftOutcome(
        draft_id=str(draft_id), draft_text=fallback_text, valid=False,
        attempts=MAX_ATTEMPTS, fallback_used=True,
        unsupported_claims=unsupported, facts=facts,
    )
