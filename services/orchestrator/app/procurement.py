"""TED gear: public contract awards -> procurement_awards.

Every tender platform in this region serves companies that want to win
contracts. This reads the same data the other way: who just won one, and is
therefore newly worth writing to. A company that closed a public contract last
month has budget, a deadline, and a reason to care how it presents itself.

Source is TED (api.ted.europa.eu/v3), the EU's official publication service.
No key, no registration; search returns notice numbers, and each notice's
eForms XML carries the parties. The XML is what matters here, because it is
the only place the winner's national registration number appears, and that
number is the key companies is unique on. An award therefore joins to a
company exactly, never by name.

The one thing this module must not get wrong is which party won. A notice
names the buyer, the winner, and often a service provider, all in the same
organisation list; confusing them would congratulate a hospital on winning its
own tender. Buyer and winner are read from two structurally separate places
(cac:ContractingParty versus efac:Tenderer) rather than by position or
heuristics, and the buyer is subtracted from the winners as a final guard.

Coverage is honest but partial: TED carries above-threshold procurement only.
Smaller contracts live in the national bulletin and are not here. Measured on
live data, about two thirds of Slovak award notices yield a usable winner IČO;
the rest are cancelled procedures or foreign winners without one.

Run:  ./.venv/bin/python -m app.procurement [days_back]
"""

import asyncio
import logging
import re
import sys
from datetime import date, timedelta

import httpx

from .db import close_pool, get_pool

log = logging.getLogger("anfair.procurement")

TED_SEARCH = "https://api.ted.europa.eu/v3/notices/search"
TED_NOTICE = "https://ted.europa.eu/en/notice/{number}/xml"
CURSOR_KEY = "ted_awards_sk"

# Contract award notices. Prior-information and contract notices announce a
# tender; only this one records who got it.
AWARD_NOTICE_TYPE = "can-standard"
_PAGE_SIZE = 100
_TIMEOUT = httpx.Timeout(45.0)
# TED is a public good, not a resource to hammer, and it rate-limits document
# fetches well below what four concurrent readers ask for.
_CONCURRENCY = 2

_ORGANIZATION = re.compile(r"<efac:Organization>(.*?)</efac:Organization>", re.S)
_ORG_ID = re.compile(r"<cbc:ID[^>]*>(ORG-\d+)<")
_COMPANY_ID = re.compile(r"<cbc:CompanyID[^>]*>\s*([\w/-]{4,20})\s*<")
_ORG_NAME = re.compile(r"<cbc:Name[^>]*>(.*?)</cbc:Name>", re.S)
_BUYER_ORG = re.compile(
    r"<cac:ContractingParty>.*?<cbc:ID[^>]*>(ORG-\d+)<", re.S
)
_TENDERER_ORG = re.compile(r"<efac:Tenderer>\s*<cbc:ID[^>]*>(ORG-\d+)<")
_PAYABLE = re.compile(r'<cbc:PayableAmount currencyID="(\w+)">([\d.]+)<')
_LOWER_TENDER = re.compile(r'<cbc:LowerTenderAmount currencyID="(\w+)">([\d.]+)<')
# The contract's own title, not the first name in the document: that one is
# the publishing authority (ÚVO), which appears in every notice.
_PROJECT = re.compile(
    r"<cac:ProcurementProject>.*?<cbc:Name[^>]*>(.*?)</cbc:Name>", re.S
)
# Slovak notices wrap human text in CDATA, so a plain [^<]+ capture reads
# nothing at all.
_CDATA = re.compile(r"^\s*<!\[CDATA\[(.*?)\]\]>\s*$", re.S)


def _text(raw: str | None) -> str | None:
    if raw is None:
        return None
    inner = _CDATA.match(raw)
    value = (inner.group(1) if inner else raw).strip()
    return value or None

# A Slovak IČO is 6 to 8 digits; a Czech one is 8. Anything else in the field
# (a VAT number, a foreign registration) is not a key we can join on.
_ICO = re.compile(r"^\d{6,8}$")


def _parse_organisations(xml: str) -> dict[str, dict]:
    orgs: dict[str, dict] = {}
    for block in _ORGANIZATION.findall(xml):
        org_id = _ORG_ID.search(block)
        if not org_id:
            continue
        company_id = _COMPANY_ID.search(block)
        name = _ORG_NAME.search(block)
        orgs[org_id.group(1)] = {
            "ico": company_id.group(1).strip() if company_id else None,
            "name": _text(name.group(1)) if name else None,
        }
    return orgs


def parse_award(xml: str, notice_number: str) -> list[dict]:
    """One row per winner. Empty when the procedure named no winner, which is
    a normal outcome (cancelled or unsuccessful), not a parse failure."""
    orgs = _parse_organisations(xml)
    buyer_ids = set(_BUYER_ORG.findall(xml))
    winner_ids = set(_TENDERER_ORG.findall(xml)) - buyer_ids
    if not winner_ids:
        return []

    buyer_name = next(
        (orgs[b]["name"] for b in buyer_ids if orgs.get(b, {}).get("name")), None
    )
    amount = _PAYABLE.search(xml) or _LOWER_TENDER.search(xml)
    title = _PROJECT.search(xml)

    rows = []
    for org_id in sorted(winner_ids):
        org = orgs.get(org_id) or {}
        ico = (org.get("ico") or "").strip()
        if not _ICO.match(ico):
            # A foreign winner with no national ID cannot be joined to a
            # company, and an award we cannot attribute is not a signal.
            continue
        rows.append({
            "notice_number": notice_number,
            "winner_ico": ico,
            "winner_name": org.get("name"),
            "buyer_name": buyer_name,
            "title": _text(title.group(1)) if title else None,
            "currency": amount.group(1) if amount else None,
            "amount": float(amount.group(2)) if amount else None,
        })
    return rows


async def _search(client: httpx.AsyncClient, since: date, page: int) -> dict:
    body = {
        "query": (
            f"notice-type={AWARD_NOTICE_TYPE} AND place-of-performance=SVK "
            f"AND publication-date>={since:%Y%m%d}"
        ),
        "fields": ["publication-number", "publication-date"],
        "limit": _PAGE_SIZE,
        "page": page,
        "scope": "ALL",
    }
    resp = await client.post(TED_SEARCH, json=body)
    resp.raise_for_status()
    return resp.json()


async def _fetch_notice(
    client: httpx.AsyncClient, gate: asyncio.Semaphore, number: str
) -> str | None:
    """TED rate-limits document fetches, and a 429 here silently costs a whole
    award: the first full run lost most of a month's notices that way. Backs
    off and retries rather than dropping the signal."""
    async with gate:
        delay = 2.0
        for attempt in range(1, 4):
            try:
                resp = await client.get(TED_NOTICE.format(number=number))
                if resp.status_code == 429:
                    raise httpx.HTTPStatusError(
                        "rate limited", request=resp.request, response=resp
                    )
                resp.raise_for_status()
                return resp.text
            except httpx.HTTPError as exc:
                status = getattr(getattr(exc, "response", None), "status_code", None)
                if attempt == 3 or (status is not None and status not in (429, 500, 502, 503)):
                    log.warning("TED notice %s unreachable: %s", number, exc)
                    return None
                await asyncio.sleep(delay)
                delay *= 2
        return None


async def ingest(days_back: int = 30) -> dict:
    """Pull Slovak award notices published in the window and store every
    attributable winner. Idempotent: re-running overwrites the same rows."""
    pool = await get_pool()
    since = date.today() - timedelta(days=days_back)

    gate = asyncio.Semaphore(_CONCURRENCY)
    notices: list[tuple[str, str]] = []
    async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
        page = 1
        while True:
            payload = await _search(client, since, page)
            batch = payload.get("notices") or []
            if not batch:
                break
            notices.extend(
                (n["publication-number"], (n.get("publication-date") or "")[:10])
                for n in batch
            )
            if len(notices) >= (payload.get("totalNoticeCount") or 0):
                break
            page += 1

        # Notices already stored are not fetched again. Every run used to pull
        # the XML for the whole window regardless -- a 20-day catch-up read
        # 213 notices to learn that 192 of them were already in the pool --
        # which is what made a wide window expensive and forced it narrow.
        #
        # Safe because a TED notice is immutable: a correction is published as
        # a new number rather than by editing the old one, so re-reading one
        # already parsed can only produce what is already stored.
        known = {
            r["notice_number"]
            for r in await pool.fetch(
                "select notice_number from procurement_awards "
                "where notice_number = any($1)",
                [number for number, _ in notices],
            )
        }
        fresh = [(number, pub) for number, pub in notices if number not in known]
        log.info("TED: %d award notices since %s, %d not yet stored",
                 len(notices), since, len(fresh))
        documents = await asyncio.gather(
            *(_fetch_notice(client, gate, number) for number, _ in fresh)
        )
        notices = fresh

    stored = 0
    unattributable = 0
    for (number, published), xml in zip(notices, documents):
        if not xml:
            continue
        rows = parse_award(xml, number)
        if not rows:
            unattributable += 1
            continue
        for row in rows:
            # A tender winner belongs in the pool whether or not the registry
            # walk has reached it: this company is pre-qualified by definition,
            # since the state just paid it. The first full run stored 154
            # awards and matched none of them to an existing company, which is
            # the argument for sourcing here rather than only enriching.
            if row["winner_name"]:
                await pool.execute(
                    """insert into companies (country, ico, name, source)
                       values ('SK', $1, $2, 'ted_award')
                       on conflict (country, ico) do update
                         set updated_at = now()""",
                    row["winner_ico"], row["winner_name"],
                )
            await pool.execute(
                """insert into procurement_awards
                     (notice_number, country, winner_ico, winner_name,
                      buyer_name, title, amount, currency, publication_date,
                      source_url)
                   values ($1, 'SK', $2, $3, $4, $5, $6, $7, $8, $9)
                   on conflict (notice_number, winner_ico) do update
                     set amount = excluded.amount,
                         currency = excluded.currency,
                         winner_name = coalesce(excluded.winner_name,
                                                procurement_awards.winner_name),
                         buyer_name = coalesce(excluded.buyer_name,
                                               procurement_awards.buyer_name)""",
                number, row["winner_ico"], row["winner_name"], row["buyer_name"],
                row["title"], row["amount"], row["currency"],
                date.fromisoformat(published) if published else date.today(),
                f"https://ted.europa.eu/en/notice/{number}",
            )
            stored += 1

    matched = await pool.fetchval(
        """select count(distinct a.winner_ico)
           from procurement_awards a
           join companies c on c.country = a.country and c.ico = a.winner_ico
           where a.publication_date >= $1""",
        since,
    )
    await pool.execute(
        """insert into sourcing_state (key, last_id) values ($1, 0)
           on conflict (key) do update set updated_at = now()""",
        CURSOR_KEY,
    )
    return {
        "notices_seen": len(notices),
        "awards_stored": stored,
        "no_attributable_winner": unattributable,
        "already_in_pool": matched,
    }


async def enrich_missing_nace(limit: int = 150) -> dict:
    """Fill in the industry code for pool companies that arrived without one.

    TED names the winner but not its trade: the notice carries CPV codes,
    which describe what was bought rather than what the company does. So a
    company sourced from an award has no NACE, and a watch filtered by
    industry silently matches none of them, which is precisely the case the
    feature exists for (measured: 142 companies with a fresh award, one with a
    NACE code).

    RPO has it, and we already speak to RPO. Bounded per run and politely
    concurrent, because this is somebody's public service.
    """
    from .scrapers.registry_lookup import registry_lookup

    pool = await get_pool()
    rows = await pool.fetch(
        """select ico from companies
           where country = 'SK' and nace_code is null and source = 'ted_award'
           order by updated_at desc
           limit $1""",
        limit,
    )
    if not rows:
        return {"looked_up": 0, "filled": 0}

    gate = asyncio.Semaphore(4)

    async def one(ico: str) -> tuple[str, str | None]:
        async with gate:
            try:
                result = await registry_lookup({"country": "SK", "ico": ico})
                return ico, result.get("nace_code")
            except Exception:
                # A company missing from RPO is not an error worth failing the
                # ingest over; it simply keeps its unknown industry.
                return ico, None

    results = await asyncio.gather(*(one(r["ico"]) for r in rows))
    filled = 0
    for ico, nace in results:
        if not nace:
            continue
        await pool.execute(
            "update companies set nace_code = $2, updated_at = now() "
            "where country = 'SK' and ico = $1",
            ico, nace,
        )
        filled += 1
    log.info("nace enrichment: %d looked up, %d filled", len(rows), filled)
    return {"looked_up": len(rows), "filled": filled}


async def recent_award(country: str, ico: str, within_days: int) -> dict | None:
    """The company's most recent attributable win inside the window, or None.
    Used both as a scoring signal and as the 'why now' of the letter."""
    pool = await get_pool()
    row = await pool.fetchrow(
        """select notice_number, winner_name, buyer_name, title, amount,
                  currency, publication_date, source_url
           from procurement_awards
           where country = $1 and winner_ico = $2
             and publication_date >= current_date - $3::int
           order by publication_date desc
           limit 1""",
        country, ico, within_days,
    )
    return dict(row) if row else None


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    days = int(sys.argv[1]) if len(sys.argv) > 1 else 30

    async def main():
        print(await ingest(days))
        await close_pool()

    asyncio.run(main())
