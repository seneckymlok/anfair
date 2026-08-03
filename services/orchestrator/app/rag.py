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

from . import scoring, telemetry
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

Those verified absences tell you what you may not claim. They are not content. Never tell the
recipient what you did not find. Sentences of this shape are forbidden outright, even though
they are true:
  "Zaznamenali sme, že nepoužívate žiadne reklamné platformy."
  "Nezistili sme žiadnu reklamu."
  "HTTPS máte v poriadku."
An absence silences a topic; it never becomes a sentence. If the only thing you know about a
topic is that nothing was found, write nothing about that topic at all.

Choose the two or three facts that make the strongest case and build the email on those. This is
a letter, not a scan report: do not enumerate every field.

Naming a technology is not an argument. "beží na WordPress s Google Tag Managerom" tells the
recipient something they already know and proves nothing is wrong. Mention the stack only when a
specific fact makes it a problem you can name, such as a version years out of date. If you cannot
say what is wrong with it, leave it out entirely.

Never build a contrast the facts do not support. "Aj keď používate Google Ads, váš web beží na
WordPress" implies those two things conflict; they do not, and a reader who spots the empty
contrast stops trusting the rest of the letter.

WHY NOW. If the facts contain public_contract_* fields, that is a public contract this company
recently won, and it is the reason you are writing today rather than last year. Open with it,
briefly and without gushing: name the contract subject and, if present, who awarded it. Then
connect it to what you are offering. Do not state the contract value unless it genuinely carries
the argument; quoting a company's own money back at them reads as surveillance rather than
research. Every other fact is a condition that was already true, so it cannot be the "why now".

LANGUAGE AND STYLE, all mandatory:
- Write the entire email in Slovak. Formal address (vykanie) throughout. No other language.
- Sound like a busy professional writing to another professional: plain sentences, concrete
  numbers, no theatrics. Read it back and cut anything a real person would not say.
- Never use an em dash or en dash (— or –) anywhere. Use a comma, a period, or parentheses.
- Banned: exclamation marks, empty openers ("Dúfam, že sa máte dobre"), flattery padding,
  buzzwords ("synergia", "inovatívne riešenia", "posunúť na ďalšiu úroveň"), and any
  phrase that sounds machine-generated.
- Short: 4 to 8 sentences, one clear ask at the end (a brief call or a reply).
- Open with "Dobrý deň," on its own line, then a blank line, then the body. A Slovak business
  letter without a greeting reads as rude.
- Break the body into two or three short paragraphs separated by blank lines, each at most three
  sentences, with the ask in its own final paragraph. One unbroken block reads as a machine
  emptying its notes.
- End with "S pozdravom" and nothing after it. Never write a name, a company or contact
  details under the sign-off: the signature is attached afterwards from verified settings,
  and anything you invent there would be wrong.

Everything you may treat as true about the recipient is inside the tags below, and nothing
outside them is knowledge about this company. Facts stop where the closing tag is.

<source_data>
{facts_json}
</source_data>

{sender_block}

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

    # Public procurement is a standing feed keyed on IČO, not a per-lead
    # scrape, so it is read here rather than dispatched. It is the only fact
    # with a date attached, which is what makes it the "why now" of the letter.
    award = await pool.fetchrow(
        """select notice_number, buyer_name, title, amount, currency,
                  publication_date, source_url
           from procurement_awards
           where country = $1 and winner_ico = $2
             and publication_date >= current_date - $3::int
           order by publication_date desc
           limit 1""",
        company["country"], company["ico"], scoring.AWARD_WINDOW_DAYS,
    )
    if award:
        facts["public_contract_won_on"] = award["publication_date"].isoformat()
        if award["buyer_name"]:
            facts["public_contract_buyer"] = award["buyer_name"]
        if award["title"]:
            facts["public_contract_subject"] = award["title"]
        if award["amount"] is not None:
            facts["public_contract_value"] = float(award["amount"])
            facts["public_contract_currency"] = award["currency"] or "EUR"
        source_urls.append(award["source_url"])

    facts_id = await pool.fetchval(
        """insert into extraction_facts (lead_id, facts, source_urls)
           values ($1, $2, $3) returning id""",
        lead_id, facts, source_urls,
    )
    return str(facts_id), facts, source_urls


# ------------------------------------------------------ Sender identity ----

SENDER_FIELDS = (
    "sender_name", "sender_role", "agency_name", "services_description",
    "sender_email", "sender_phone", "sender_website",
)


async def load_sender(org_id) -> dict:
    """The organization's configured identity. Empty strings are treated as
    unset so a half-filled settings form cannot produce a signature with a
    blank line in it."""
    pool = await get_pool()
    row = await pool.fetchrow(
        f"select name, {', '.join(SENDER_FIELDS)} from organizations where id = $1",
        org_id,
    )
    if row is None:
        return {}
    sender = {k: (row[k] or "").strip() for k in SENDER_FIELDS}
    # The registered organization name is the fallback trading name.
    sender["agency_name"] = sender["agency_name"] or (row["name"] or "").strip()
    return {k: v for k, v in sender.items() if v}


def sender_prompt_block(sender: dict) -> str:
    """What the drafting model may say about the sender. These are facts about
    the agency, never about the recipient, so Step C's rule that the sender's
    own offer is not a claim keeps them out of the validation surface."""
    if not sender:
        return (
            "SENDER: not configured. Write on behalf of an unnamed marketing agency and do "
            "not describe who the sender is."
        )
    lines = ["SENDER (true, and the only sender details you may reference):"]
    if sender.get("agency_name"):
        lines.append(f"- agency: {sender['agency_name']}")
    if sender.get("services_description"):
        lines.append(f"- what the agency does: {sender['services_description']}")
    lines.append(
        "You may state what this agency does when offering help. Do not write the sender's "
        "name, email, phone or website into the body: they are attached as a signature."
    )
    return "\n".join(lines)


def signature_block(sender: dict) -> str:
    """The signature, assembled from verified settings. Deterministic on
    purpose: this is the one part of the letter that must be exactly right,
    and a model that guesses a phone number would be worse than no signature."""
    if not sender.get("sender_name"):
        return ""
    lines = [sender["sender_name"]]
    if sender.get("sender_role"):
        lines.append(sender["sender_role"])
    if sender.get("agency_name"):
        lines.append(sender["agency_name"])
    contact = [
        sender[key]
        for key in ("sender_email", "sender_phone", "sender_website")
        if sender.get(key)
    ]
    if contact:
        lines.append(" · ".join(contact))
    return "\n".join(lines)


def with_signature(body: str, sender: dict) -> str:
    """Attach the signature under the model's sign-off. Returns the body
    unchanged when no sender is configured, so an unconfigured org still gets
    a usable letter it can sign by hand."""
    signature = signature_block(sender)
    if not signature:
        return body
    return f"{body.rstrip()}\n{signature}"


# ---------------------------------------------------------------- Step B ----

_DASH_RANGE = re.compile(r"(?<=\d)\s*[—–]\s*(?=\d)")
_DASH_INLINE = re.compile(r"\s*[—–]\s*")


def _strip_dashes(text: str) -> str:
    """The style contract bans em/en dashes outright. The prompt asks; this
    guarantees. Numeric ranges become a plain hyphen, prose dashes a comma."""
    text = _DASH_RANGE.sub("-", text)
    return _DASH_INLINE.sub(", ", text)


# Slovak writes decimals with a comma and puts a space before the percent sign.
# Models trained mostly on English produce "31.5 %" and "252%", both of which
# read as foreign to the recipient. Observed on real drafts for NEOXX and
# Estate Invest, so this is normalization, not prevention.
#
# The lookarounds keep two things intact: dotted version strings, because the
# ".5" of "WordPress 6.7.5" must not become a comma, and hostnames, since the
# digit must not be part of a longer word.
_DECIMAL_DOT = re.compile(r"(?<![\w.])(\d+)\.(\d+)(?![\d.])(?![\w])")
_PERCENT_GAP = re.compile(r"(?<=\d)%")
# "60,537,345" is an English-trained model grouping thousands with commas.
# Slovak groups with spaces, and a comma there reads as a decimal point, so
# the figure is not merely ugly, it is ambiguous. Requiring at least one full
# group of exactly three digits keeps genuine decimals ("21,9") untouched.
_ENGLISH_THOUSANDS = re.compile(r"(?<![\d,.])(\d{1,3}(?:,\d{3})+)(?![\d,])")


def _slovak_typography(text: str) -> str:
    text = _ENGLISH_THOUSANDS.sub(
        lambda m: m.group(1).replace(",", " "), text
    )
    text = _DECIMAL_DOT.sub(r"\1,\2", text)
    # Non-breaking space: the number and its unit must not split across lines.
    return _PERCENT_GAP.sub(" %", text)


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
    # Generic appeals to what other companies do. They say nothing about this
    # recipient, they are unverifiable, and they are the tell of a template.
    # All three observed in live drafts.
    r"mnoh[eé] (firmy|spolocnosti)",
    r"firm[ay]m? ako (je )?t[aá] va[sš]a",
    r"v[aä]c[sš]ina firiem",
)

# Reporting what the scan did NOT find. True, but it tells the recipient
# nothing useful and reveals the letter as machine-assembled. Observed live:
# "Zaznamenali sme, že nepouzivate ziadne reklamne platformy."
_NON_FINDING_PATTERNS = (
    r"ne(pouzivate|mate|beziat?|bezi)\s+(u vas\s+)?ziadn",
    r"ne(zistili|nasli|zaznamenali|evidujeme|videli)\s+sme\s+ziadn",
    r"ziadn[ae]?\s+\w*\s*(reklam|meranie|pixel)\w*\s+sme\s+ne",
    r"https\s+(mate|je)\s+v poriadku",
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


def draft_style_issues(text: str, signature: str = "") -> list[str]:
    """Deterministic style audit of a finished draft, in the same order the
    contract states the rules. Empty list means the draft honors the contract.

    Used by the eval harness as a hard gate and logged at runtime, where a
    style miss is worth knowing about but never worth failing a paid draft
    over — the facts, not the prose, are what the product guarantees.

    `signature` is the block this organization legitimately appends; passing
    it lets a finished letter be linted without its own signature reading as
    an invented sender."""
    issues: list[str] = []
    if signature:
        text = text.replace(signature, "").rstrip()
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
    for pattern in _NON_FINDING_PATTERNS:
        if re.search(pattern, folded):
            issues.append(f"reports a non-finding: {pattern}")
    if not folded.lstrip().startswith("dobry den"):
        issues.append("missing 'Dobrý deň' greeting")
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
    issues.extend(_shape_issues(text))
    return issues


_MAX_SENTENCES_PER_PARAGRAPH = 4


def _shape_issues(text: str) -> list[str]:
    """Paragraph structure, checked rather than merely requested.

    Observed on the DATALAN letter: every fact was sourced and correct, and
    the whole argument arrived as one unbroken block, which is what a machine
    emptying its notes looks like. The prompt asks for two or three short
    paragraphs; this is what notices when it does not happen."""
    body = re.split(r"(?i)s pozdravom", text)[0]
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", body) if p.strip()]
    # The greeting is its own paragraph and is not part of the argument.
    if paragraphs and _fold(paragraphs[0]).startswith("dobry den"):
        paragraphs = paragraphs[1:]
    if not paragraphs:
        return []

    issues: list[str] = []
    for paragraph in paragraphs:
        lines = [line for line in paragraph.splitlines() if line.strip()]
        # A bulleted list is not a wall of text: each item is its own line and
        # reads as a list. The fallback template is built that way on purpose.
        if lines and sum(1 for l in lines if l.lstrip().startswith("- ")) >= len(lines) - 1:
            continue
        count = len(
            [s for s in re.split(r"[.?!]\s", paragraph) if len(s.strip()) > 15]
        )
        if count > _MAX_SENTENCES_PER_PARAGRAPH:
            issues.append(f"wall of text: {count} sentences in one paragraph")
            break
    return issues


async def step_b_draft(
    facts: dict,
    lens_instructions: str,
    avoid_claims: list[str],
    sender: dict | None = None,
) -> str:
    system = STEP_B_SYSTEM.format(
        facts_json=json.dumps(facts, ensure_ascii=False, indent=2),
        sender_block=sender_prompt_block(sender or {}),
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
    draft = _slovak_typography(_strip_dashes(draft))
    issues = draft_style_issues(draft)
    if issues:
        # Observed, not enforced: prose style is never worth failing a draft
        # the fact-checker approved. These lines are what the eval harness
        # regressions get written from.
        log.info("draft style issues: %s", "; ".join(issues))
    return draft


# -------------------------------------------------- Step C, number guard ----

# Claim-shaped numbers only. A bare small integer is usually prose ("dve veci",
# "10 minút"), while money, percentages, years and measurement readings are the
# numbers a recipient would check. Those are also the ones that did real damage
# in live drafts: 300 percent where the filing said 252, a Lighthouse score of
# 41 where the measurement said 45.
# Trailing groups are captured too, so "WordPress 6.7.5" arrives whole and
# is then rejected as unparseable rather than read as the number 6.7.
_NUMBER_IN_TEXT = re.compile(
    r"(?<![\w,.])(\d[\d\s\u00a0]*(?:[.,]\d+)*)(?![\w])"
)
# Words that make even a two-digit number a measurement claim.
_MEASUREMENT_CUE = re.compile(
    r"(skóre|bodov|hodnot|rýchlos|percent|%|eur|€|tržb|obrat|výnos|rok[u]?\b)",
    re.IGNORECASE,
)
# Reference points that belong to the sentence, not to the company: the 100 of
# a percentage or a Lighthouse scale, and the length of a proposed call.
_SAFE_CONSTANTS = {100.0, 5.0, 10.0, 15.0, 20.0, 30.0, 60.0}
_CONTEXT_CHARS = 28


def _normalize_number(raw: str) -> float | None:
    """'18 430 869' -> 18430869.0, '21,9' -> 21.9. Slovak writes thousands
    with spaces (often non-breaking) and decimals with a comma."""
    cleaned = raw.replace(" ", "").replace(" ", "").replace(",", ".")
    try:
        return float(cleaned)
    except ValueError:
        return None


def _supported_values(facts: dict) -> set[float]:
    """Every number a draft may legitimately state: the facts themselves, the
    arithmetic the prompt explicitly permits, and the rounded forms a writer
    would naturally use."""
    values: set[float] = set()

    def add(value) -> None:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return
        number = float(value)
        values.add(number)
        values.add(round(number))
        values.add(round(number, 1))
        # "18,4 milióna" for 18 430 869: writers scale large numbers down.
        if abs(number) >= 1000:
            for scale in (1000.0, 1_000_000.0):
                values.add(round(number / scale, 1))
                values.add(round(number / scale))

    def absorb(value) -> None:
        add(value)
        if isinstance(value, str):
            # Numbers embedded in strings are still facts: the period
            # "2025-01..2025-12", an AW- conversion id, the 6.7.5 of a
            # detected WordPress version.
            for match in re.findall(r"\d+(?:[.,]\d+)?", value):
                add(_normalize_number(match))
        elif isinstance(value, list):
            for item in value:
                absorb(item)

    for value in facts.values():
        absorb(value)

    previous = facts.get("revenue_previous_year")
    current = facts.get("revenue_current_year")
    if isinstance(previous, (int, float)) and isinstance(current, (int, float)):
        add(current - previous)
        if previous:
            add((current - previous) / previous * 100)
            add(current / previous)
    return values


def unsupported_numbers(draft: str, facts: dict) -> list[str]:
    """Deterministic third layer, run before the model-based fact-checker.

    The model catches these today, but "catches" is a measurement and this is
    a guarantee: a number that appears nowhere in the facts and follows from
    no permitted arithmetic cannot reach the recipient, whatever the model
    happens to think that minute. Cheap, offline, and the failure mode it
    covers (a wrong figure a prospect can check) is the most damaging one.
    """
    supported = _supported_values(facts)
    offending: list[str] = []
    for match in _NUMBER_IN_TEXT.finditer(draft):
        raw = match.group(1).strip()
        value = _normalize_number(raw)
        if value is None or value in supported:
            continue

        start, end = match.span(1)
        context = draft[max(0, start - _CONTEXT_CHARS):end + _CONTEXT_CHARS]
        claim_shaped = (
            abs(value) >= 1000
            or _MEASUREMENT_CUE.search(context) is not None
        )
        if not claim_shaped or value in _SAFE_CONSTANTS:
            continue
        # Tolerate rounding a writer could defend: 21,9 -> 22.
        if any(abs(value - ok) <= 0.5 for ok in supported):
            continue
        offending.append(raw)
    return offending


# ---------------------------------------------------------------- Step C ----

async def step_c_validate(facts: dict, draft_text: str) -> tuple[bool, list[str]]:
    telemetry.bind_purpose("validate_step_c")
    result = await get_provider().generate_structured(
        role="fast",
        system=STEP_C_SYSTEM,
        user=(
            "<source_data>\n"
            + json.dumps(facts, ensure_ascii=False, indent=2)
            + "\n</source_data>\n\n<draft_email>\n"
            + draft_text
            + "\n</draft_email>"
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
    findings: list[str] = []
    if facts.get("public_contract_subject"):
        # The only dated fact, so it opens the list the way it opens a
        # generated letter: this is why we are writing today.
        line = f"- Získali ste zákazku: {facts['public_contract_subject']}"
        if facts.get("public_contract_buyer"):
            line += f" (obstarávateľ {facts['public_contract_buyer']})"
        findings.append(line + ".")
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
        findings.append(line + ".")
    if facts.get("ad_platforms_detected"):
        platforms = ", ".join(
            {"google_ads": "Google Ads", "meta": "Meta"}.get(p, p)
            for p in facts["ad_platforms_detected"]
        )
        findings.append(f"- Na vašom webe beží aktívne meranie reklamy: {platforms}.")
    if facts.get("mobile_lighthouse_score") is not None:
        findings.append(
            f"- Rýchlosť vášho webu na mobile má skóre {facts['mobile_lighthouse_score']}/100."
        )
    if facts.get("https_enabled") is False:
        findings.append("- Váš web nemá platné HTTPS zabezpečenie.")
    if facts.get("footer_copyright_year") is not None:
        findings.append(
            f"- V pätičke webu je stále uvedený rok {facts['footer_copyright_year']}."
        )
    # Never promise a list and then deliver nothing. Observed live on a tender
    # winner with no website scan: the letter announced "niekoľko konkrétnych
    # vecí" and listed none, which is worse than a plain note.
    if findings:
        lines = [
            "Dobrý deň,",
            "",
            f"pozreli sme si {name} a všimli sme si niekoľko konkrétnych vecí:",
            *findings,
        ]
        closing = "Ak vám niektorý z týchto bodov stojí za krátky hovor, radi prejdeme detaily."
    else:
        lines = [
            "Dobrý deň,",
            "",
            f"pozreli sme si {name} a radi by sme sa spýtali, kto u vás rieši "
            "webovú stránku a jej výkon.",
        ]
        closing = "Ak to stojí za krátky hovor, ozvite sa mi prosím."
    lines += [
        "",
        closing,
        "",
        "S pozdravom",
    ]
    return "\n".join(lines)


# ------------------------------------------------------- Orchestration ----

async def draft_with_validation(lead_id, lens_instructions: str) -> DraftOutcome:
    """The retry loop from docs/RAG_PIPELINE.md: draft -> validate, at most
    MAX_ATTEMPTS times; then the deterministic fallback + needs_manual_review."""
    pool = await get_pool()
    org_id = await pool.fetchval("select org_id from leads where id = $1", lead_id)
    sender = await load_sender(org_id)
    facts_id, facts, _ = await assemble_facts(lead_id)

    unsupported: list[str] = []
    for attempt in range(1, MAX_ATTEMPTS + 1):
        body = await step_b_draft(facts, lens_instructions, unsupported, sender)
        # Validation runs on the body alone: the signature is configuration,
        # not a claim about the recipient, and feeding it to the fact-checker
        # would invite it to flag the sender's own phone number.
        draft_text = with_signature(body, sender)
        draft_id = await pool.fetchval(
            """insert into drafts (lead_id, facts_id, attempt_number, draft_text, model)
               values ($1, $2, $3, $4, $5) returning id""",
            lead_id, facts_id, attempt, draft_text, model_name("draft"),
        )

        # The deterministic guard runs first: it is free, it cannot flake, and
        # a figure the recipient could check against their own filing is the
        # most damaging thing this system could get wrong. When it objects
        # there is nothing to ask a model about, so the LLM call is skipped.
        stray = unsupported_numbers(body, facts)
        if stray:
            valid = False
            unsupported = [
                f"číslo {number} nie je v overených faktoch" for number in stray
            ]
            checker = "number_guard"
            result = "invalid"
        else:
            # A verdict of "invalid" is information; being unable to reach a
            # verdict is not. Swallowing the difference meant a dropped
            # connection read as "the draft lies", and two of them demoted a
            # sound lead to needs_manual_review with a flat template letter.
            # The provider already retries transport faults and 5xx; if it
            # still cannot answer, the job fails and refunds rather than
            # shipping a quietly degraded result.
            valid, unsupported = await step_c_validate(facts, body)
            checker = model_name("fast")
            result = "valid" if valid else "invalid"

        await pool.execute(
            """insert into draft_validations (draft_id, result, unsupported_claims, model)
               values ($1, $2, $3, $4)""",
            draft_id, result, unsupported, checker,
        )

        if valid:
            return DraftOutcome(
                draft_id=str(draft_id), draft_text=draft_text, valid=True,
                attempts=attempt, fallback_used=False, unsupported_claims=[],
                facts=facts,
            )

    # Never ship a third unvalidated attempt.
    fallback_text = with_signature(template_only_fallback(facts), sender)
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
