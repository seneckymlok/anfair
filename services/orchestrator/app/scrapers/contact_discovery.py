"""contact_discovery: the email address and phone number to actually write to.

Everything upstream of this produced a company; this produces a recipient.
Sources are the company's own pages, fetched in the order a person would look:
the contact page first, then the homepage, then the about page. Where an
address was found decides how much it is trusted, because an address printed
on /kontakt is offered for contact, while one buried in a script tag is not.

Two failure modes matter more than coverage:

A wrong address is worse than none. Analytics, CDN and template addresses
litter real pages (sentry.io, wixpress.com, @2x.png read as an address by a
naive regex), so extraction is followed by an exclusion pass, and anything on a
domain unrelated to the site is dropped unless it is a plain freemail account.

Obfuscation is respected, not defeated. "meno (at) firma.sk" is a person
asking not to be harvested; a scraper that unpicks that is doing something
the site owner explicitly refused. Only mailto: links and plain text count.

params: {"url": "...", "country": "SK"}
result: {"emails": [{"value","label","confidence","page"}],
         "phones": [{"value","confidence","page"}], "pages_checked": [...]}
"""

import logging
import re
from html import unescape
from urllib.parse import unquote, urljoin, urlsplit

import httpx

from .registry_lookup import ScraperError

log = logging.getLogger("anfair.scrapers.contact_discovery")

_TIMEOUT = httpx.Timeout(10.0)
_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0 Safari/537.36"
)
_MAX_PAGE_BYTES = 500_000

# Contact page first: an address there is offered, not merely present.
_PATHS = ("/kontakt", "/kontakty", "/contact", "", "/o-nas", "/about")
_HIGH_CONFIDENCE_PATHS = ("/kontakt", "/kontakty", "/contact")

# A lookbehind rather than \b at the start: in "mailto:%20info@firma.sk" a
# word boundary sits between "%" and "2", so \b let the match begin at "20info"
# and produced a second, bogus address alongside the real one. Starting only
# where no address character precedes keeps the percent-encoding intact for
# unquote() to undo. Observed live on datalan.sk.
_EMAIL = re.compile(
    r"(?<![A-Za-z0-9._%+-])[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"
)
_MAILTO = re.compile(r'mailto:([^"\'?>\s]+)', re.I)

# Slovak and Czech numbers: +421/+420 or a national 09xx trunk, tolerating the
# spaces, slashes and brackets real sites print them with.
_PHONE = re.compile(
    r"(?:(?:\+|00)\s?42[01]|0)\s?(?:\d[\s/.-]?){8,11}\d"
)

# Addresses that belong to tooling rather than to the company.
_EMAIL_NOISE = (
    "example.com", "example.org", "domain.com", "email.com", "yourdomain",
    "sentry.io", "wixpress.com", "wix.com", "squarespace.com", "shopify.com",
    "godaddy.com", "cloudflare.com", "google.com", "gstatic.com",
    "schema.org", "w3.org", "jquery.com", "bootstrapcdn", "fontawesome",
    "sentry-next", "@2x", "@3x", ".png", ".jpg", ".jpeg", ".gif", ".svg",
    ".webp", ".css", ".js", "no-reply", "noreply", "donotreply",
)
_FREEMAIL = (
    "gmail.com", "zoznam.sk", "azet.sk", "centrum.sk", "post.sk",
    "outlook.com", "hotmail.com", "seznam.cz", "email.cz", "icloud.com",
)

# Inbox names that say what the address is for. Sales and management beat a
# general inbox, which beats an accounting one.
_ROLE_HINTS = (
    ("obchod", "obchod"), ("sales", "obchod"), ("predaj", "obchod"),
    ("marketing", "marketing"), ("office", "office"), ("info", "info"),
    ("kontakt", "info"), ("sekretariat", "sekretariát"),
    ("fakturacia", "fakturácia"), ("uctovnictvo", "účtovníctvo"),
    ("podpora", "podpora"), ("support", "podpora"), ("servis", "servis"),
    ("personal", "personalistika"), ("kariera", "personalistika"),
    ("hr@", "personalistika"),
)

# A freemail inbox named after a role is template filler, not a contact:
# "info@gmail.com" belongs to nobody. A small company genuinely using freemail
# writes its own name in the local part. Observed live on neoxx.sk.
_GENERIC_LOCALS = frozenset(
    {"info", "kontakt", "contact", "office", "admin", "mail", "email", "post"}
)
_ROLE_RANK = {
    "obchod": 0, "marketing": 1, "office": 2, "sekretariát": 3, "info": 4,
    None: 5, "podpora": 6, "servis": 7, "fakturácia": 8, "účtovníctvo": 9,
}


def _registrable(host: str) -> str:
    parts = (host or "").lower().removeprefix("www.").split(".")
    return ".".join(parts[-2:]) if len(parts) >= 2 else (host or "").lower()


def classify_email(value: str, site_domain: str) -> tuple[str, str | None] | None:
    """(cleaned, role) or None when the address is not the company's."""
    # mailto: values arrive percent-encoded ("mailto:%20info@firma.sk"), and a
    # leading %20 otherwise survives as part of the local part.
    email = unquote(unescape(value)).strip().strip(".,;:()<>[]'\"").lower()
    if email.count("@") != 1 or len(email) > 120:
        return None
    if any(marker in email for marker in _EMAIL_NOISE):
        return None
    local, _, domain = email.partition("@")
    if not local or len(domain) < 4 or ".." in email:
        return None
    # An address on an unrelated domain is somebody else's, unless it is a
    # freemail account, which small companies genuinely use as their own.
    is_freemail = _registrable(domain) in _FREEMAIL
    if _registrable(domain) != site_domain and not is_freemail:
        return None
    if is_freemail and local in _GENERIC_LOCALS:
        return None
    role = next((label for hint, label in _ROLE_HINTS if hint in local), None)
    return email, role


def normalize_phone(raw: str) -> str | None:
    """International form, or None when the digits cannot be one."""
    digits = re.sub(r"[^\d+]", "", raw)
    if digits.startswith("00"):
        digits = "+" + digits[2:]
    if digits.startswith("0"):  # national trunk
        digits = "+421" + digits[1:]
    if not digits.startswith("+"):
        digits = "+" + digits
    body = digits[1:]
    if not body.isdigit() or not (11 <= len(body) <= 13):
        return None
    if not body.startswith(("420", "421")):
        return None
    return digits


async def _fetch(client: httpx.AsyncClient, url: str) -> str | None:
    try:
        resp = await client.get(url)
    except httpx.HTTPError:
        return None
    if resp.status_code >= 400 or "html" not in resp.headers.get("content-type", ""):
        return None
    return resp.text[:_MAX_PAGE_BYTES]


def extract(html: str, site_domain: str) -> tuple[dict[str, str | None], set[str]]:
    """(emails -> role, phones) found on one page."""
    emails: dict[str, str | None] = {}
    # mailto: is an explicit invitation and survives text obfuscation.
    for candidate in [*_MAILTO.findall(html), *_EMAIL.findall(html)]:
        classified = classify_email(candidate, site_domain)
        if classified:
            email, role = classified
            emails.setdefault(email, role)

    phones: set[str] = set()
    # Strip tags first: attributes and inline scripts are full of digit runs
    # that look like numbers.
    text = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", html, flags=re.S | re.I)
    text = unescape(re.sub(r"<[^>]+>", " ", text))
    for match in _PHONE.findall(text):
        number = normalize_phone(match)
        if number:
            phones.add(number)
    return emails, phones


async def contact_discovery(params: dict) -> dict:
    url = (params.get("url") or "").strip()
    if not url:
        raise ScraperError(f"contact_discovery needs url, got {params!r}")
    if not url.startswith(("http://", "https://")):
        url = f"https://{url}"
    site_domain = _registrable(urlsplit(url).hostname or "")

    emails: dict[str, dict] = {}
    phones: dict[str, dict] = {}
    checked: list[str] = []

    async with httpx.AsyncClient(
        timeout=_TIMEOUT, follow_redirects=True, headers={"User-Agent": _UA}
    ) as client:
        for path in _PATHS:
            page_url = urljoin(url, path) if path else url
            html = await _fetch(client, page_url)
            checked.append(path or "/")
            if not html:
                continue
            confidence = "high" if path in _HIGH_CONFIDENCE_PATHS else "medium"
            found_emails, found_phones = extract(html, site_domain)
            for email, role in found_emails.items():
                # First sighting wins, and the contact page is visited first,
                # so an address there keeps its higher confidence.
                emails.setdefault(email, {
                    "value": email, "label": role,
                    "confidence": confidence, "page": page_url,
                })
            for phone in found_phones:
                phones.setdefault(phone, {
                    "value": phone, "confidence": confidence, "page": page_url,
                })

    ordered = sorted(
        emails.values(), key=lambda e: _ROLE_RANK.get(e["label"], 5)
    )
    return {
        "emails": ordered[:10],
        "phones": list(phones.values())[:5],
        "pages_checked": checked,
    }
