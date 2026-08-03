"""registry_lookup: one company, straight from the official registry.

Verified API shapes (probed live before this was written):

SK — RPO, two calls:
  GET https://api.statistics.sk/rpo/v1/search?identifier={ico}
    -> {"results": [{"id": 937053, ...}]}
  GET https://api.statistics.sk/rpo/v1/entity/{id}
    -> full record: legalForms[] ({value:{value,code},validFrom,validTo?}),
       fullNames[], addresses[], establishment, statisticalCodes.

CZ — ARES, one call:
  GET https://ares.gov.cz/ekonomicke-subjekty-v-be/rest/ekonomicke-subjekty/{ico}
    -> {ico, obchodniJmeno, pravniForma, datumVzniku, datumZaniku, czNace[], sidlo{...}}

params: {"country": "SK"|"CZ", "ico": "..."}
result (matches scraper_registry.output_schema for this key):
  {"legal_form": str, "active": bool, "nace_code": str?, "established_on": str?}
"""

import httpx

from .http_retry import get_with_retry

RPO_BASE = "https://api.statistics.sk/rpo/v1"
ARES_BASE = "https://ares.gov.cz/ekonomicke-subjekty-v-be/rest/ekonomicke-subjekty"

_TIMEOUT = httpx.Timeout(15.0)


class ScraperError(Exception):
    """Raised for any condition that should fail the job (and refund)."""


def _current(entries: list[dict] | None) -> dict | None:
    """RPO history lists: the current entry is the one without validTo."""
    if not entries:
        return None
    for entry in entries:
        if not entry.get("validTo"):
            return entry
    return entries[-1]


def _statutory_bodies(entity: dict) -> list[dict]:
    """Current statutory representatives as {name, role}.

    RPO also returns each person's home address. That is personal data we have
    no purpose for, and keeping it because the response happened to include it
    is exactly the reasoning data protection exists to prevent; only the name
    and the function are read.
    """
    people: list[dict] = []
    seen: set[str] = set()
    for entry in entity.get("statutoryBodies") or []:
        if entry.get("validTo"):
            continue  # a former director is not a contact
        name = ((entry.get("personName") or {}).get("formatedName") or "").strip()
        if not name or name in seen:
            continue
        seen.add(name)
        role = (
            (entry.get("statutoryBodyMember") or {}).get("value")
            or (entry.get("stakeholderType") or {}).get("value")
        )
        people.append({"name": name, "role": role})
    return people[:8]


async def _lookup_sk(client: httpx.AsyncClient, ico: str) -> dict:
    search = await get_with_retry(
        client, f"{RPO_BASE}/search", params={"identifier": ico}
    )
    search.raise_for_status()
    results = search.json().get("results") or []
    if not results:
        raise ScraperError(f"RPO: no entity found for ICO {ico}")

    entity_id = results[0]["id"]
    detail = await get_with_retry(client, f"{RPO_BASE}/entity/{entity_id}")
    detail.raise_for_status()
    entity = detail.json()

    legal_form_entry = _current(entity.get("legalForms"))
    legal_form = (
        (legal_form_entry or {}).get("value", {}).get("value") or "unknown"
    )

    # RPO marks a defunct entity by closing its full-name validity; a live one
    # has a current (open-ended) name entry.
    active = _current(entity.get("fullNames")) is not None and not entity.get(
        "terminatedOn"
    )

    # statisticalCodes is an object (verified live), with the NACE main
    # activity at statisticalCodes.mainActivity.{code,value}.
    stat_codes = entity.get("statisticalCodes") or {}
    nace_code = (stat_codes.get("mainActivity") or {}).get("code")

    people = _statutory_bodies(entity)

    return {
        "legal_form": legal_form,
        "active": bool(active),
        **({"statutory_bodies": people} if people else {}),
        **({"nace_code": nace_code} if nace_code else {}),
        **(
            {"established_on": entity["establishment"]}
            if entity.get("establishment")
            else {}
        ),
    }


async def _lookup_cz(client: httpx.AsyncClient, ico: str) -> dict:
    resp = await get_with_retry(client, f"{ARES_BASE}/{ico}")
    if resp.status_code == 404:
        raise ScraperError(f"ARES: no entity found for ICO {ico}")
    resp.raise_for_status()
    entity = resp.json()

    nace_list = entity.get("czNace") or []
    return {
        "legal_form": str(entity.get("pravniForma") or "unknown"),
        "active": entity.get("datumZaniku") is None,
        **({"nace_code": str(nace_list[0])} if nace_list else {}),
        **(
            {"established_on": entity["datumVzniku"]}
            if entity.get("datumVzniku")
            else {}
        ),
    }


async def registry_lookup(params: dict) -> dict:
    country = (params.get("country") or "").upper()
    ico = (params.get("ico") or "").strip()
    if country not in ("SK", "CZ") or not ico:
        raise ScraperError(f"registry_lookup needs country SK|CZ and ico, got {params!r}")

    async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
        if country == "SK":
            return await _lookup_sk(client, ico)
        return await _lookup_cz(client, ico)
