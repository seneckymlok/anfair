"""ad_pixel_detect: does this website carry paid-acquisition tracking?

Detection is two-tier, each tier verified against a live site before this was
written (not against documentation examples):

Tier 1 — inline tags in the served HTML (the classic SMB paste; verified on
bepon.sk, which carries both `AW-11406868611` and `fbq('init'` inline):
  gtag loader / config with an AW- conversion id
  fbq('init', '<15-16 digit id>')  or a fbevents.js script tag

Tier 2 — Google Tag Manager (verified on datart.cz): the HTML only carries a
GTM-XXXX container id, but the *compiled container JS* at
googletagmanager.com/gtm.js?id=GTM-XXXX statically exposes the configured tags:
an AW- id appears verbatim, and a configured Meta pixel shows up as the
(escaped) `connect.facebook.net\\/...\\/fbevents.js` loader plus the pixel id
as a quoted 15-16 digit constant. Slashes are backslash-escaped inside that JS,
so the patterns tolerate `\\/`.

Known limitation, on purpose: consent-gated sites (a CMP that injects all tags
only after cookie consent — e.g. dedoles.sk) are invisible to any static fetch
and would need a headless browser with consent simulation. Those come back as
"nothing detected", which under-reports ad spend but never invents it; for the
Performance & Growth Lens a false negative costs a lead, a false positive would
corrupt the outreach draft.

params: {"url": "..."}
result (matches scraper_registry.output_schema):
  {"ad_platforms_detected": [...], "google_ads_conversion_id": str|None,
   "meta_pixel_id": str|None}
"""

import re

import httpx

from .registry_lookup import ScraperError

_TIMEOUT = httpx.Timeout(20.0)
_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0 Safari/537.36"
)

_GOOGLE_ADS_ID = re.compile(r"\bAW-(\d{9,11})\b")
_META_INIT = re.compile(r"fbq\(\s*['\"]init['\"]\s*,\s*['\"](\d{14,17})['\"]")
# Tolerates the backslash-escaped slashes found in compiled gtm.js.
_META_LOADER = re.compile(r"connect\.facebook\.net[\\/\w.'\"-]*?fbevents\.js")
_GTM_CONTAINER = re.compile(r"\bGTM-[A-Z0-9]{4,10}\b")
_QUOTED_PIXEL_ID = re.compile(r"[\"'](\d{15,16})[\"']")

GTM_JS_URL = "https://www.googletagmanager.com/gtm.js"


def _scan(text: str) -> dict:
    google = _GOOGLE_ADS_ID.search(text)
    meta_init = _META_INIT.search(text)
    meta_loader = _META_LOADER.search(text)
    return {
        "google_id": f"AW-{google.group(1)}" if google else None,
        "meta_init_id": meta_init.group(1) if meta_init else None,
        "meta_loader": bool(meta_loader),
    }


async def ad_pixel_detect(params: dict) -> dict:
    url = (params.get("url") or "").strip()
    if not url:
        raise ScraperError(f"ad_pixel_detect needs url, got {params!r}")
    if not url.startswith(("http://", "https://")):
        url = f"https://{url}"

    async with httpx.AsyncClient(
        timeout=_TIMEOUT, follow_redirects=True, headers={"User-Agent": _UA}
    ) as client:
        try:
            resp = await client.get(url)
        except httpx.HTTPError as exc:
            raise ScraperError(f"fetch failed for {url}: {exc}") from exc
        if resp.status_code >= 400:
            raise ScraperError(f"{url} returned HTTP {resp.status_code}")

        html = resp.text
        found = _scan(html)
        source_tier = "inline"

        # Tier 2: nothing inline, but a GTM container is referenced — the
        # compiled container JS is public and exposes the configured tags.
        gtm_match = _GTM_CONTAINER.search(html)
        if gtm_match and not (found["google_id"] or found["meta_init_id"] or found["meta_loader"]):
            try:
                gtm_resp = await client.get(
                    GTM_JS_URL, params={"id": gtm_match.group(0)}
                )
                if gtm_resp.status_code == 200:
                    container = _scan(gtm_resp.text)
                    if container["meta_loader"] and not container["meta_init_id"]:
                        # In compiled GTM JS the pixel id is a quoted numeric
                        # constant near the tag config, not an fbq() call.
                        pixel = _QUOTED_PIXEL_ID.search(gtm_resp.text)
                        container["meta_init_id"] = pixel.group(1) if pixel else None
                    found = container
                    source_tier = "gtm_container"
            except httpx.HTTPError:
                pass  # tier 2 is best-effort; tier 1's empty result stands

    platforms: list[str] = []
    if found["google_id"]:
        platforms.append("google_ads")
    if found["meta_init_id"] or found["meta_loader"]:
        platforms.append("meta")

    return {
        "ad_platforms_detected": platforms,
        "google_ads_conversion_id": found["google_id"],
        "meta_pixel_id": found["meta_init_id"],
        "detection_tier": source_tier if platforms else None,
    }
