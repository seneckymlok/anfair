"""The anti-hallucination 3-step chain from docs/RAG_PIPELINE.md.

Step A (assemble_facts) is deliberately LLM-free: every field is copied from a
company row or a succeeded scrape job result, each of which traces to a
specific registry response or regex match. That, not any prompt, is the
guardrail Steps B and C build on.

Step B drafts with the provider's "draft" model (bounded writing task — no
thinking, low max_tokens). Step C fact-checks with the "fast" model through a
schema-forced call so the verdict is machine-parseable (see llm.py for the
provider port). Two failed validations in a row fall
back to a deterministic template and mark the lead needs_manual_review; a
third unvalidated LLM attempt is never shipped.

Billing note: one /draft request charges ai.draft_step_b + ai.validate_step_c
exactly once each, no matter how many internal attempts the retry loop makes.
A forced rewrite is Anfair's quality cost, not the user's.
"""

import json
import logging
import re
from dataclasses import dataclass

from . import telemetry
from .db import get_pool
from .llm import get_provider, model_name

log = logging.getLogger("anfair.rag")

MAX_ATTEMPTS = 2

STEP_B_SYSTEM = """You are drafting a single, short cold outreach email on behalf of a marketing agency.

You may state a fact in this email ONLY if it appears explicitly in the JSON below, or is a
direct arithmetic result of numbers that appear in it (for example, you may say revenue grew by
21.9% only because both revenue_previous_year and revenue_current_year are present and that
percentage is their exact computed difference).

If a detail would make the email better but is not in the JSON, do not include it, do not imply
it, and do not hedge around it with vague language that suggests you know it anyway ("your
industry is booming", "companies like yours"). Write only from what is here.

An empty or false value is a verified finding, not a gap to fill. "ad_platforms_detected": []
means the site was scanned and no advertising was found: never write that they advertise.
"https_enabled": true means HTTPS works: never claim it is missing. Contradicting a recorded
value is the worst error you can make here, worse than a bland email.

Those verified absences tell you what you may not claim. They are not content: never report a
non-finding to the recipient ("nezistili sme žiadnu reklamu", "HTTPS je v poriadku"). Nobody
wants a list of what is fine about their company.

Choose the two or three facts that make the strongest case and build the email on those. This is
a letter, not a scan report: do not enumerate every field, and do not mention a technology
version unless it carries the argument.

LANGUAGE AND STYLE, all mandatory:
- Write the entire email in Slovak. Formal address (vykanie) throughout. No other language.
- Sound like a busy professional writing to another professional: plain sentences, concrete
  numbers, no theatrics. Read it back and cut anything a real person would not say.
- Never use an em dash or en dash (— or –) anywhere. Use a comma, a period, or parentheses.
- Banned: exclamation marks, empty openers ("Dúfam, že sa máte dobre"), flattery padding,
  buzzwords ("synergia", "inovatívne riešenia", "posunúť na ďalšiu úroveň"), and any
  phrase that sounds machine-generated.
- Short: 4 to 8 sentences, one clear ask at the end (a brief call or a reply).
- Do not invent a sender name or company. End with "S pozdravom" and nothing after it.

FACTS:
{facts_json}

{lens_specific_instructions}

Output only the email body. No subject line, no explanation of what you did."""

STEP_C_SYSTEM = """You are a fact-checker, not a writer. You will be given a JSON of verified facts and a drafted
email. The email is written in Slovak while the facts use English keys; judge every claim by
meaning, not by wording or language. List every factual claim the email makes (a number, a name,
a date, an event). For each claim, decide:

- SUPPORTED: it appears verbatim in the JSON.
- COMPUTABLE: it is a direct arithmetic result of numbers present in the JSON (show the
  computation).
- UNSUPPORTED: neither of the above.

A statement is a claim no matter how it is phrased. Background context, subordinate clauses and
asides count: "vo vašom rastúcom odvetví, kde dopyt stúpa" asserts something about the
recipient's market, and is UNSUPPORTED unless the JSON contains it. So do soft quantities
("približne tretinu konverzií", "väčšina návštevníkov") and anything the email implies it knows
about the recipient's customers, competitors, staff, history or plans.

The following are NOT claims about the recipient and must never be marked UNSUPPORTED:
- the sender's own offer, opinion or capability ("vieme web zrýchliť", "zvyčajne sa to dá
  zlepšiť"), questions, and greetings;
- conditional or hypothetical reasoning about what would or could change ("rýchlejší web by
  lepšie zvládol návštevnosť", "to môže brzdiť konverzie"), as long as it invents no quantity.
  "Prichádzate o tretinu konverzií" states a measured loss and IS a claim; "pomalý web môže
  znižovať konverzie" is an argument and is not.

Judge the whole email this way, then decide.

If any claim is UNSUPPORTED, the draft is invalid. Do not rewrite the email yourself."""

_VALIDATION_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["valid", "unsupported_claims"],
    "properties": {
        "valid": {"type": "boolean"},
        "unsupported_claims": {"type": "array", "items": {"type": "string"}},
    },
}

# Registry URLs recorded as fact provenance in extraction_facts.source_urls.
_REGISTRY_URLS = {
    "SK": "https://api.statistics.sk/rpo/v1",
    "CZ": "https://ares.gov.cz/ekonomicke-subjekty-v-be/rest/ekonomicke-subjekty",
}


@dataclass
class DraftOutcome:
    draft_id: str
    draft_text: str
    valid: bool
    attempts: int
    fallback_used: bool
    unsupported_claims: list[str]
    facts: dict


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
        if "revenue_previous_year" in facts or "revenue_current_year" in facts:
            # RegisterUZ statements are EUR; without this the draft model has
            # to guess a currency, which Step C then (correctly) rejects.
            facts["revenue_currency"] = "EUR"
        source_urls.append("https://www.registeruz.sk/cruz-public/api")

    if "ad_pixel_detect" in results:
        pix = results["ad_pixel_detect"]["result"]
        # Record the empty list too. A checked-and-found-nothing is a verified
        # fact, and omitting it invited the draft model to assume the opposite
        # (observed live: a draft claiming NEOXX runs Google Ads when the scan
        # found none). Explicit absence is what Step C validates against.
        facts["ad_platforms_detected"] = pix.get("ad_platforms_detected") or []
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

_DASH_RANGE = re.compile(r"(?<=\d)\s*[—–]\s*(?=\d)")
_DASH_INLINE = re.compile(r"\s*[—–]\s*")


def _strip_dashes(text: str) -> str:
    """The style contract bans em/en dashes outright. The prompt asks; this
    guarantees. Numeric ranges become a plain hyphen, prose dashes a comma."""
    text = _DASH_RANGE.sub("-", text)
    return _DASH_INLINE.sub(", ", text)


# Phrases that read as machine-written or as filler in Slovak cold outreach.
# Matched case-insensitively on the folded text; each entry is a real pattern
# seen in generated drafts, not a guess at what a model might write.
_SLOP_PATTERNS = (
    r"dufam,? ze sa mate dobre",
    r"verim,? ze sa mate",
    r"v dnesnej (dobe|digitalnej dobe)",
    r"neustale sa meniac",
    r"posunut (vas biznis |vase podnikanie )?na (dalsiu|vyssiu) uroven",
    r"inovativn[ye] riesen",
    r"synerg",
    r"win-win",
    r"na mieru sit[ye]",
    r"komplexn[ye] riesenia",
    r"spickov[ye] sluzby",
    r"ako iste viete",
    r"dovolujem si vas oslovit s ponukou",
)

# A draft must read as Slovak. Diacritics alone are not proof (Czech shares
# them), so require function words that are Slovak and not Czech.
_SLOVAK_MARKERS = (
    "vaše", "vašej", "váš", "vašu", "sme", "ktoré", "ktorý", "a to",
    "spoločnosť", "stránk", "webe", "tržb", "pozdravom", "dobrý deň",
)


def _fold(text: str) -> str:
    import unicodedata

    return (
        unicodedata.normalize("NFKD", text.lower())
        .encode("ascii", "ignore")
        .decode()
    )


def draft_style_issues(text: str) -> list[str]:
    """Deterministic style audit of a finished draft, in the same order the
    contract states the rules. Empty list means the draft honors the contract.

    Used by the eval harness as a hard gate and logged at runtime, where a
    style miss is worth knowing about but never worth failing a paid draft
    over — the facts, not the prose, are what the product guarantees."""
    issues: list[str] = []
    folded = _fold(text)

    if re.search(r"[—–]", text):
        issues.append("contains em/en dash")
    if "!" in text:
        issues.append("contains exclamation mark")
    # Judge the body, not the sign-off: "S pozdravom" appended to an English
    # letter is exactly the failure this check exists to catch, and one
    # marker is too easy to hit by accident. Two distinct markers in the body
    # is the bar.
    body = text.lower().split("s pozdravom", 1)[0]
    if sum(1 for marker in _SLOVAK_MARKERS if marker in body) < 2:
        issues.append("does not read as Slovak")
    for pattern in _SLOP_PATTERNS:
        if re.search(pattern, folded):
            issues.append(f"filler phrase: {pattern}")
    if "s pozdravom" not in folded:
        issues.append("missing 'S pozdravom' sign-off")
    else:
        # Nothing may follow the sign-off: a model that invents "Ján Novák,
        # Anfair s.r.o." there is inventing a sender.
        tail = folded.split("s pozdravom", 1)[1].strip(" \n.,")
        if tail:
            issues.append(f"invented sender after sign-off: {tail[:40]!r}")

    sentences = [s for s in re.split(r"[.?!]\s", text) if len(s.strip()) > 15]
    if len(sentences) > 10:
        issues.append(f"too long: {len(sentences)} sentences")
    return issues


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
    telemetry.bind_purpose("draft_step_b")
    draft = await get_provider().generate_text(
        role="draft",
        system=system,
        user="Write the outreach email now, in Slovak.",
        max_tokens=1024,
    )
    draft = _strip_dashes(draft)
    issues = draft_style_issues(draft)
    if issues:
        # Observed, not enforced: prose style is never worth failing a draft
        # the fact-checker approved. These lines are what the eval harness
        # regressions get written from.
        log.info("draft style issues: %s", "; ".join(issues))
    return draft


# ---------------------------------------------------------------- Step C ----

async def step_c_validate(facts: dict, draft_text: str) -> tuple[bool, list[str]]:
    telemetry.bind_purpose("validate_step_c")
    result = await get_provider().generate_structured(
        role="fast",
        system=STEP_C_SYSTEM,
        user=(
            "VERIFIED FACTS:\n"
            + json.dumps(facts, ensure_ascii=False, indent=2)
            + "\n\nDRAFTED EMAIL:\n"
            + draft_text
        ),
        schema=_VALIDATION_SCHEMA,
        tool_name="report_validation",
        tool_description="Report whether the draft only states supported or computable facts.",
        max_tokens=1024,
        strict=True,
    )
    return bool(result["valid"]), list(result["unsupported_claims"])


# ------------------------------------------------------------- Fallback ----

def _sk_number(value) -> str:
    """Slovak number formatting: non-breaking thousands groups, no trailing
    .0 on whole numbers. The fallback ships verbatim to a real company, so
    '5236183.0' is not acceptable output."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value)
    if number == int(number):
        return f"{int(number):,}".replace(",", " ")
    return f"{number:,.1f}".replace(",", " ").replace(".", ",")


def template_only_fallback(facts: dict) -> str:
    """Deterministic, fact-interpolated email: no free-text generation at all.
    Ships only what Step A verified; reads flat but can never hallucinate.
    Slovak, formal, no dashes of any kind in running text."""
    name = facts.get("company_name", "vašu spoločnosť")
    lines = [
        "Dobrý deň,",
        "",
        f"pozreli sme si {name} a všimli sme si niekoľko konkrétnych vecí:",
    ]
    if facts.get("revenue_growth_pct") is not None:
        line = f"- Tržby medziročne vzrástli o {_sk_number(facts['revenue_growth_pct'])} %"
        if (
            facts.get("revenue_previous_year") is not None
            and facts.get("revenue_current_year") is not None
        ):
            line += (
                f" (z {_sk_number(facts['revenue_previous_year'])} na "
                f"{_sk_number(facts['revenue_current_year'])} "
                f"{facts.get('revenue_currency', 'EUR')})"
            )
        lines.append(line + ".")
    if facts.get("ad_platforms_detected"):
        platforms = ", ".join(
            {"google_ads": "Google Ads", "meta": "Meta"}.get(p, p)
            for p in facts["ad_platforms_detected"]
        )
        lines.append(f"- Na vašom webe beží aktívne meranie reklamy: {platforms}.")
    if facts.get("mobile_lighthouse_score") is not None:
        lines.append(
            f"- Rýchlosť vášho webu na mobile má skóre {facts['mobile_lighthouse_score']}/100."
        )
    if facts.get("https_enabled") is False:
        lines.append("- Váš web nemá platné HTTPS zabezpečenie.")
    if facts.get("footer_copyright_year") is not None:
        lines.append(
            f"- V pätičke webu je stále uvedený rok {facts['footer_copyright_year']}."
        )
    lines += [
        "",
        "Ak vám niektorý z týchto bodov stojí za krátky hovor, radi prejdeme detaily.",
        "",
        "S pozdravom",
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
            lead_id, facts_id, attempt, draft_text, model_name("draft"),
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
            draft_id, result, unsupported, model_name("fast"),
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
