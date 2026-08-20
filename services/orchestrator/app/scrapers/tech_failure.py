"""tech_failure_grade: is this website technically failing its paid traffic?

Six independent signals, each a real observation, never an estimate:

1. https_enabled — an actual HTTPS fetch with certificate verification. A site
   that only answers on http://, or whose cert fails validation, is False.
2. mobile_lighthouse_score — Google PageSpeed Insights v5 (strategy=mobile),
   performance category.
3. accessibility_score / ux_issues — the accessibility and best-practices
   categories from the *same* PSI call. Nothing extra is billed or awaited for
   this: PSI scores every requested category from one Lighthouse run, so
   asking for three costs exactly what asking for one did. Added because the
   performance-only call was discarding two categories it was already paying
   for — measured live, a site scoring 38 on performance separately failed
   color-contrast, link-name, and button-name, defects a prospect can verify
   in their own browser in ten seconds. ux_issues lists the specific binary
   audits that failed (id + human title), not a re-derived opinion.
   Requires ANFAIR_PSI_API_KEY (free); the keyless shared quota is permanently
   exhausted (verified live: 429). Without a key, or on PSI failure, every PSI
   field is null and the reason is recorded — the other signals still stand.
4. tech_stack — fingerprints from the fetched HTML and response headers
   (generator meta, wp-content, framework markers, x-powered-by/server).
5. footer_copyright_year — the newest year adjacent to a © / copyright marker;
   a stale year is a cheap, honest "nobody maintains this site" signal.

params: {"url": "https://..."}
result (matches scraper_registry.output_schema after 0032):
  {"mobile_lighthouse_score": num|null, "https_enabled": bool,
   "footer_copyright_year": num|null, "tech_stack": [str],
   "accessibility_score": num|null, "best_practices_score": num|null,
   "ux_issues": [{"id": str, "title": str}], ...extras}
"""

import re
from urllib.parse import urlsplit

import httpx

from ..config import get_settings

PSI_URL = "https://www.googleapis.com/pagespeedonline/v5/runPagespeed"

_FETCH_TIMEOUT = httpx.Timeout(20.0)
_PSI_TIMEOUT = httpx.Timeout(90.0)  # a mobile Lighthouse run routinely takes 30-60s

_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0 Safari/537.36"
)

# (marker in html-lowercase, label). Order matters only for readability.
_HTML_SIGNATURES = [
    ("wp-content/", "WordPress"),
    ("cdn.shopify.com", "Shopify"),
    ("wix.com", "Wix"),
    ("website-files.com", "Webflow"),
    ("/media/jui/", "Joomla"),
    ("drupal-", "Drupal"),
    ("prestashop", "PrestaShop"),
    ("__next_data__", "Next.js"),
    ("data-reactroot", "React"),
    ("ng-version=", "Angular"),
    ("data-v-app", "Vue"),
    ("shoptet", "Shoptet"),
    ("googletagmanager.com/gtm.js", "Google Tag Manager"),
]

_GENERATOR_RE = re.compile(
    r'<meta[^>]+name=["\']generator["\'][^>]+content=["\']([^"\']+)["\']', re.I
)
_COPYRIGHT_RE = re.compile(
    r"(?:©|&copy;|\(c\)|copyright)[^<>\n]{0,40}?((?:19|20)\d{2})(?:\s*[-–]\s*((?:19|20)\d{2}))?",
    re.I,
)


class ScraperError(Exception):
    pass


def _tech_stack(html: str, headers: httpx.Headers) -> list[str]:
    lowered = html.lower()
    stack: list[str] = []

    generator = _GENERATOR_RE.search(html)
    if generator:
        stack.append(generator.group(1).strip())

    for marker, label in _HTML_SIGNATURES:
        if marker in lowered and not any(label.lower() in s.lower() for s in stack):
            stack.append(label)

    for header in ("x-powered-by", "server"):
        value = headers.get(header)
        if value and value.lower() not in ("cloudflare", "nginx", "apache"):
            stack.append(f"{header}: {value}")
    return stack


def _footer_year(html: str) -> int | None:
    years = []
    for match in _COPYRIGHT_RE.finditer(html):
        years.append(int(match.group(2) or match.group(1)))
    return max(years) if years else None


# Binary Lighthouse audits worth naming to a prospect verbatim: each is a
# single concrete defect a browser's own devtools would confirm, not a
# composite score. Kept short and specific on purpose — "your buttons have no
# accessible name" survives Step C's fact-check; "your UX is bad" would not.
_UX_AUDITS = ("color-contrast", "link-name", "button-name", "errors-in-console")


def _category_score(categories: dict, key: str) -> int | None:
    score = categories.get(key, {}).get("score")
    return round(score * 100) if score is not None else None


async def _psi_run(url: str) -> tuple[dict, str | None]:
    """One Lighthouse run, every category this scraper reads. PSI scores
    whatever categories are requested from the single run it already performs,
    so asking for three costs exactly what asking for one did — this used to
    request performance alone and threw the rest away.

    Returns (fields, note): fields is the psi_* keys below (all None on
    failure), note is a human reason recorded on the result, never raised —
    a missing PSI reading must not fail the whole scrape."""
    empty = {
        "mobile_lighthouse_score": None, "accessibility_score": None,
        "best_practices_score": None, "ux_issues": [],
    }
    api_key = get_settings().psi_api_key
    if not api_key:
        return empty, "no ANFAIR_PSI_API_KEY configured"

    params = [
        ("url", url), ("strategy", "mobile"),
        ("category", "performance"), ("category", "accessibility"),
        ("category", "best-practices"), ("key", api_key),
    ]
    async with httpx.AsyncClient(timeout=_PSI_TIMEOUT) as client:
        resp = await client.get(PSI_URL, params=params)
    if resp.status_code != 200:
        detail = resp.json().get("error", {}).get("message", "")[:200]
        return empty, f"PSI http {resp.status_code}: {detail}"

    lr = resp.json().get("lighthouseResult", {})
    categories = lr.get("categories", {})
    performance = _category_score(categories, "performance")
    if performance is None:
        return empty, "PSI returned no performance score"

    audits = lr.get("audits", {})
    issues = [
        {"id": key, "title": audits[key].get("title", key)}
        for key in _UX_AUDITS
        if key in audits and audits[key].get("score") == 0
    ]
    return {
        "mobile_lighthouse_score": performance,
        "accessibility_score": _category_score(categories, "accessibility"),
        "best_practices_score": _category_score(categories, "best-practices"),
        "ux_issues": issues,
    }, None


async def tech_failure_grade(params: dict) -> dict:
    url = (params.get("url") or "").strip()
    if not url:
        raise ScraperError(f"tech_failure_grade needs a url, got {params!r}")
    host = urlsplit(url if "//" in url else f"https://{url}").netloc
    if not host:
        raise ScraperError(f"tech_failure_grade: cannot parse host from {url!r}")

    html, headers, https_enabled, final_url = "", httpx.Headers(), False, None
    async with httpx.AsyncClient(
        timeout=_FETCH_TIMEOUT, follow_redirects=True, headers={"User-Agent": _UA}
    ) as client:
        try:
            resp = await client.get(f"https://{host}")
            resp.raise_for_status()
            https_enabled = resp.url.scheme == "https"
            html, headers, final_url = resp.text, resp.headers, str(resp.url)
        except httpx.HTTPError:
            # No working HTTPS. The site may still exist on plain http — that
            # is itself the finding, and we still want the other signals.
            try:
                resp = await client.get(f"http://{host}")
                resp.raise_for_status()
                https_enabled = resp.url.scheme == "https"  # http may redirect to https
                html, headers, final_url = resp.text, resp.headers, str(resp.url)
            except httpx.HTTPError as exc:
                raise ScraperError(f"site unreachable over https and http: {exc}") from exc

    psi_fields, psi_note = await _psi_run(final_url or f"https://{host}")

    return {
        **psi_fields,
        "https_enabled": https_enabled,
        "footer_copyright_year": _footer_year(html),
        "tech_stack": _tech_stack(html, headers),
        # Extra context (output_schema allows additional properties):
        "final_url": final_url,
        **({"lighthouse_note": psi_note} if psi_note else {}),
    }
