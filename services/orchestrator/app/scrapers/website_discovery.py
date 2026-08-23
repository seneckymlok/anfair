"""website_discovery: find a company's website and prove it's really theirs.

Two candidate sources, one gate:

Candidates — (1) deterministic guesses built from the legal name (suffixes like
"spol. s r.o." / "a. s." / "v likvidácii" stripped, diacritics folded, token
joins × {.sk,.com,.eu}); (2) up to 3 domains proposed by the "fast" LLM, which
often knows the brand name when it differs from the legal name. LLM output is
treated as untrusted input, never as a result: proposals that aren't plausible
bare domains, or that sit on a known directory/registry domain, are discarded
before fetching.

Verification — every surviving candidate is fetched (https, redirects
followed) and must prove ownership on its homepage or a /kontakt page:

  ico_match   the company's IČO appears in the page text (SK law requires the
              business ID in a company site's imprint, so genuine sites carry
              it — usually in the footer or contact page). Spaced forms
              ("36 123 456") are recognized.
  name_match  the normalized company name appears, no parked-/for-sale-page
              marker does, and the domain sits on the company's country TLD
              (a brand match on a foreign .com is near-tautological — it could
              be any company in the world with that name). Weaker; only used
              when no candidate ico-matches.

No candidate verifying is a *successful* job with website_url null — a
truthful "no verifiable website", which downstream treats as absence of
evidence. The scraper never returns an unverified guess.

params: {"country": "SK", "ico": "...", "name": "..."}
        (+ "follow_up_scrapers": [...], consumed by the worker, not here)
result: {"website_url": str|None, "verification": "ico_match"|"name_match"|None,
         "candidates_checked": [...]}
"""

import logging
import re
import unicodedata
from urllib.parse import urlsplit

import httpx

from ..llm import LLMNotConfigured, get_provider
from .registry_lookup import ScraperError

log = logging.getLogger("anfair.scrapers.website_discovery")

_TIMEOUT = httpx.Timeout(8.0)
_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0 Safari/537.36"
)
_MAX_CANDIDATES = 10
_MAX_PAGE_BYTES = 400_000  # footers and imprints live well within this

# Legal-form and status suffixes that are part of the registered name but never
# part of the brand/domain. Longest first so "spol. s r.o." wins over "s r.o.".
_NAME_NOISE = re.compile(
    r"""
    ,?\s*(
        spolo[cč]nos[tť]\s+s\s+ru[cč]en[ií]m\s+obmedzen[yý]m
      | akciov[aá]\s+spolo[cč]nos[tť]
      | v\s+likvid[aá]cii
      | v\s+konkurze
      | spol\.?\s*s\s*r\.?\s*o\.?
      | s\.?\s*r\.?\s*o\.?
      | a\.?\s*s\.?
      | k\.?\s*s\.?
      | v\.?\s*o\.?\s*s\.?
      | [sš]\.?\s*p\.?
      | n\.?\s*o\.?
      | v\s+skratke.*
    )\s*$
    """,
    re.IGNORECASE | re.VERBOSE,
)

# Sites that legitimately display every Slovak company's name and IČO —
# a match there proves nothing about ownership.
_DIRECTORY_DOMAINS = {
    "finstat.sk", "orsr.sk", "zrsr.sk", "registeruz.sk", "statistics.sk",
    "foaf.sk", "azet.sk", "zoznam.sk", "atlas.sk", "zlatestranky.sk",
    "indexpodnikatela.sk", "edb.sk", "obchodnyregister.sk", "justice.gov.sk",
    "firmy.sk", "podnikajte.sk", "kompass.com", "ariregister.rik.ee",
    "facebook.com", "instagram.com", "linkedin.com", "google.com", "wikipedia.org",
}

_PARKED_MARKERS = (
    "domain for sale", "domain is for sale", "buy this domain",
    "doména na predaj", "domena na predaj", "táto doména", "domain parking",
    "parkovanie domény", "webglobe.sk/domeny", "kúpiť doménu",
)

_CONTACT_PATHS = ("/kontakt", "/kontakty", "/contact")

_PROPOSAL_SCHEMA = {
    "type": "object",
    "required": ["domains"],
    "properties": {
        "domains": {
            "type": "array",
            "items": {"type": "string"},
            "maxItems": 3,
        }
    },
}

_PROPOSAL_SYSTEM = """You guess the official website domain of a specific Slovak or Czech company.
Return up to 3 bare domains (like "example.sk" — no scheme, no path, no www) that are plausibly
the company's OWN website. Brand names often differ from the registered legal name; use what you
know. Never return directories, registries, marketplaces, or social networks (no finstat.sk,
orsr.sk, azet.sk, facebook.com and the like). If you have no plausible guess, return an empty
list — a wrong guess costs a wasted fetch, an invented one costs nothing more; do not pad."""


def normalize_name(name: str) -> str:
    """Registered name -> lowercase ascii brand base: 'NEOXX a. s.' -> 'neoxx',
    'PEKO HOLDING Ružomberok,spol. s r.o.' -> 'peko holding ruzomberok'."""
    base = name.strip()
    # Applied twice: some names stack suffixes ("... spol. s r.o. v likvidácii").
    for _ in range(3):
        stripped = _NAME_NOISE.sub("", base).strip(" ,.")
        if stripped == base:
            break
        base = stripped
    folded = unicodedata.normalize("NFKD", base)
    ascii_name = folded.encode("ascii", "ignore").decode()
    ascii_name = re.sub(r"[^a-z0-9]+", " ", ascii_name.lower())
    return re.sub(r"\s+", " ", ascii_name).strip()


def candidate_domains(name: str) -> list[str]:
    """Deterministic guesses from the normalized name. Order = likelihood:
    all-tokens-joined beats hyphenated beats first-token; .sk beats .com/.eu."""
    base = normalize_name(name)
    tokens = base.split()
    if not tokens:
        return []

    stems: list[str] = []

    def add(stem: str) -> None:
        if 3 <= len(stem) <= 40 and stem not in stems:
            stems.append(stem)

    add("".join(tokens))
    if len(tokens) > 1:
        add("-".join(tokens))
        add(tokens[0])

    domains: list[str] = []
    for tld in (".sk", ".com", ".eu"):
        for stem in stems:
            domains.append(f"{stem}{tld}")
    return domains


def ico_pattern(ico: str) -> re.Pattern:
    """IČO as printed on real sites: plain ('36123456') or spaced by law-office
    convention ('36 123 456' — any grouping). Word-bounded so a longer number
    containing the digits doesn't count."""
    spaced = r"[\s\xa0]?".join(re.escape(d) for d in ico.strip())
    return re.compile(rf"(?<!\d){spaced}(?!\d)")


def _registrable_domain(host: str) -> str:
    parts = host.lower().removeprefix("www.").split(".")
    return ".".join(parts[-2:]) if len(parts) >= 2 else host.lower()


def _clean_proposal(raw: str) -> str | None:
    """LLM proposal -> bare domain, or None when it isn't one we'd fetch."""
    candidate = raw.strip().lower()
    candidate = re.sub(r"^https?://", "", candidate)
    candidate = candidate.removeprefix("www.").split("/")[0].strip()
    if not re.fullmatch(r"[a-z0-9][a-z0-9.-]{1,60}\.[a-z]{2,10}", candidate):
        return None
    if _registrable_domain(candidate) in _DIRECTORY_DOMAINS:
        return None
    return candidate


async def _propose_domains(name: str, country: str, ico: str) -> list[str]:
    """Untrusted brand-knowledge assist; empty on any failure. Never raises."""
    try:
        result = await get_provider().generate_structured(
            role="fast",
            system=_PROPOSAL_SYSTEM,
            user=f"Company: {name}\nCountry: {country}\nIČO: {ico}",
            schema=_PROPOSAL_SCHEMA,
            tool_name="propose_domains",
            tool_description="Return plausible official website domains for this company.",
            max_tokens=256,
        )
        proposals = [d for d in map(_clean_proposal, result.get("domains", [])) if d]
        return proposals[:3]
    except LLMNotConfigured:
        return []
    except Exception as exc:
        log.warning("domain proposal failed for %r: %s", name, exc)
        return []


def _page_matches(
    text: str, ico_re: re.Pattern, name_base: str
) -> str | None:
    """Strong before weak: 'ico_match' | 'name_match' | None."""
    if ico_re.search(text):
        return "ico_match"
    lowered = text.lower()
    if any(marker in lowered for marker in _PARKED_MARKERS):
        return None
    folded = (
        unicodedata.normalize("NFKD", lowered).encode("ascii", "ignore").decode()
    )
    if name_base and len(name_base) >= 4 and name_base in re.sub(r"\s+", " ", folded):
        return "name_match"
    return None


async def _fetch_text(client: httpx.AsyncClient, url: str) -> tuple[str, str] | None:
    """(final_origin, page_text) or None when unreachable/non-HTML/redirected
    onto a directory domain."""
    try:
        resp = await client.get(url)
    except (httpx.HTTPError, httpx.InvalidURL):
        # InvalidURL is not an HTTPError. httpx raises it while *following* a
        # redirect whose Location header is malformed -- real sites do this
        # (mabo.sk/kontakt did) -- and uncaught it escapes a function whose
        # whole contract is "None when unreachable". Which is what a page we
        # cannot follow is.
        return None
    if resp.status_code >= 400:
        return None
    content_type = resp.headers.get("content-type", "")
    if "html" not in content_type and "text" not in content_type:
        return None
    final = urlsplit(str(resp.url))
    if _registrable_domain(final.hostname or "") in _DIRECTORY_DOMAINS:
        return None
    origin = f"{final.scheme}://{final.hostname}"
    return origin, resp.text[:_MAX_PAGE_BYTES]


async def website_discovery(params: dict) -> dict:
    name = (params.get("name") or "").strip()
    ico = (params.get("ico") or "").strip()
    country = (params.get("country") or "SK").strip()
    if not name or not ico:
        raise ScraperError(f"website_discovery needs name and ico, got {params!r}")

    heuristic = candidate_domains(name)
    # Bulk enrichment of the shared pool runs with use_llm off. One proposal
    # per company would spend the free tier's whole daily quota on companies
    # nobody has asked about yet, and starve the letters people are waiting
    # for. Heuristics cost nothing but a DNS lookup that mostly fails fast.
    proposed = (
        await _propose_domains(name, country, ico)
        if params.get("use_llm", True)
        else []
    )
    # Proposals first: when present they encode brand knowledge the legal name
    # lacks; heuristics still guarantee coverage. Dedup preserves order.
    merged: list[str] = []
    for domain in [*proposed, *heuristic]:
        if domain not in merged:
            merged.append(domain)
    candidates = merged[:_MAX_CANDIDATES]

    ico_re = ico_pattern(ico)
    name_base = normalize_name(name)
    checked: list[str] = []
    name_match_fallback: str | None = None

    async with httpx.AsyncClient(
        timeout=_TIMEOUT, follow_redirects=True, headers={"User-Agent": _UA}
    ) as client:
        for domain in candidates:
            checked.append(domain)
            fetched = await _fetch_text(client, f"https://{domain}")
            if fetched is None:
                continue
            origin, text = fetched

            verdict = _page_matches(text, ico_re, name_base)
            if verdict == "name_match" and not domain.endswith(
                f".{country.lower()}"
            ):
                # A brand-name match on a foreign TLD is near-tautological
                # (gradex.com naturally says "gradex") — without the IČO it
                # could be any company in the world with that name. Country
                # TLDs carry locality; the rest must prove identity.
                verdict = None
            if verdict == "name_match":
                # The right site, or a coincidence? The IČO usually lives on
                # the contact page — try to upgrade before settling for weak.
                for path in _CONTACT_PATHS:
                    sub = await _fetch_text(client, f"{origin}{path}")
                    if sub and ico_re.search(sub[1]):
                        verdict = "ico_match"
                        break
            if verdict == "ico_match":
                return {
                    "website_url": origin,
                    "verification": "ico_match",
                    "candidates_checked": checked,
                }
            if verdict == "name_match" and name_match_fallback is None:
                name_match_fallback = origin

    if name_match_fallback:
        return {
            "website_url": name_match_fallback,
            "verification": "name_match",
            "candidates_checked": checked,
        }
    return {"website_url": None, "verification": None, "candidates_checked": checked}
