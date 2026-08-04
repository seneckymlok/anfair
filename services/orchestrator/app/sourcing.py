"""SOURCE gear: capped registeruz.sk ingest -> the companies pool.

Enumerates accounting units via uctovne-jednotky paging (pokracovat-za-id
cursor, persisted in sourcing_state), pulls each unit's detail, keeps active
s.r.o./a.s. entities (pravnaForma 112/121) with an ICO and name, and upserts
them as companies rows tagged source='registeruz_ingest'. Those rows are what
"propose targets" draws from — Anfair bringing its own targets instead of
waiting for pasted ones.

Twelve concurrent detail fetches with connect retries, and one batched
write per page: the round trips to a database on another continent cost
more than every fetch on the page put together.

Run:  ./.venv/bin/python -m app.sourcing [unit_count]
"""

import asyncio
import logging
import sys

import httpx

from .db import close_pool, get_pool

log = logging.getLogger("anfair.sourcing")

CRUZ = "https://www.registeruz.sk/cruz-public/api"
# Enumerating from unit id 0 walks 1991-vintage companies — a pool of corpses
# (first live hunts surfaced firms in liquidation with no website and no
# filings). Recently-*changed* units are companies actively filing today.
# The cursor key carries the window so changing SINCE restarts cleanly instead
# of resuming an enumeration with different semantics.
SINCE = "2024-01-01"
CURSOR_KEY = f"registeruz_units_{SINCE}"
# Unit ids are handed out chronologically, and everything below this belongs to
# companies registered in the early 1990s: mostly dissolved, rarely filing, and
# almost never holding a website. A fresh database starts its cursor at zero and
# would spend its first thousand pages walking them, which is exactly what the
# production deployment did on its first night (10 companies kept out of 500
# units seen). Starting inside the modern band is not a filter, it is a
# starting line.
MODERN_UNIT_FLOOR = 1_750_000
# Measured against the live API: 4 concurrent detail fetches move ~7 companies
# a second, 16 move ~13. Twelve takes most of that gain while staying a
# reasonable neighbour to somebody's public service.
_CONCURRENCY = 12
_KEEP_FORMS = {"112", "121"}  # s.r.o., a.s. — the shell-company filter
_DEAD_MARKERS = ("v likvidácii", "v konkurze")


async def _get(client: httpx.AsyncClient, path: str, **params) -> dict:
    """One registry call, retried on transient network failure.

    httpx's transport-level retries cover connection setup only, so a read
    that dies mid-response still raises. A backfill lost its whole run to a
    single ReadError that way; at twelve concurrent requests over tens of
    thousands of calls, one blip is a certainty rather than bad luck."""
    delay = 1.0
    for attempt in range(1, 4):
        try:
            resp = await client.get(f"{CRUZ}/{path}", params=params)
            resp.raise_for_status()
            return resp.json()
        except (httpx.TransportError, httpx.HTTPStatusError) as exc:
            status = getattr(getattr(exc, "response", None), "status_code", None)
            # A 404 is an answer, not a hiccup: retrying cannot change it.
            if attempt == 3 or (status is not None and status < 500):
                raise
            log.debug("registry %s failed (%s), retry %d", path, exc, attempt)
            await asyncio.sleep(delay)
            delay *= 2
    raise RuntimeError("unreachable")


async def ingest(unit_count: int = 200) -> dict:
    pool = await get_pool()
    last_id = await pool.fetchval(
        """insert into sourcing_state (key) values ($1)
           on conflict (key) do update set key = excluded.key
           returning last_id""",
        CURSOR_KEY,
    )
    if last_id < MODERN_UNIT_FLOOR:
        log.info(
            "cursor %d is below the modern band; starting at %d",
            last_id, MODERN_UNIT_FLOOR,
        )
        last_id = MODERN_UNIT_FLOOR

    gate = asyncio.Semaphore(_CONCURRENCY)
    transport = httpx.AsyncHTTPTransport(retries=2)
    limits = httpx.Limits(max_connections=_CONCURRENCY)
    seen = kept = 0
    async with httpx.AsyncClient(
        timeout=httpx.Timeout(20.0), transport=transport, limits=limits
    ) as client:
        while seen < unit_count:
            page = await _get(
                client, "uctovne-jednotky",
                **{"zmenene-od": SINCE, "max-zaznamov": 100,
                   "pokracovat-za-id": last_id},
            )
            ids = page.get("id") or []
            if not ids:
                break

            async def _detail(uid):
                async with gate:
                    return await _get(client, "uctovna-jednotka", id=uid)

            details = await asyncio.gather(
                *(_detail(uid) for uid in ids), return_exceptions=True
            )

            # Collected, then written once. One round trip per company to a
            # database on another continent costs more than every fetch on the
            # page put together.
            batch: list[tuple] = []
            for detail in details:
                if isinstance(detail, Exception):
                    continue
                seen += 1
                name = detail.get("nazovUJ") or ""
                if (
                    detail.get("pravnaForma") in _KEEP_FORMS
                    and detail.get("ico")
                    and name
                    and not detail.get("datumZrusenia")
                    and not any(m in name.lower() for m in _DEAD_MARKERS)
                ):
                    # statement_count: how many financial statements this unit
                    # has filed — free from the detail we already fetched.
                    # Selection ranks 2+ (growth is measurable) above unknowns.
                    hints = {
                        "statement_count": len(
                            detail.get("idUctovnychZavierok") or []
                        )
                    }
                    batch.append((
                        detail["ico"], detail["nazovUJ"],
                        detail.get("skNace"), detail.get("kraj"), hints,
                    ))

            if batch:
                await pool.executemany(
                    """insert into companies
                         (country, ico, name, nace_code, region, source, raw)
                       values ('SK', $1, $2, $3, $4, 'registeruz_ingest', $5)
                       on conflict (country, ico) do update
                         set name = excluded.name,
                             nace_code = excluded.nace_code,
                             region = excluded.region,
                             raw = companies.raw || excluded.raw,
                             updated_at = now()""",
                    batch,
                )
                kept += len(batch)

            last_id = ids[-1]
            await pool.execute(
                """update sourcing_state
                   set last_id = $2, updated_at = now() where key = $1""",
                CURSOR_KEY, last_id,
            )
            if not page.get("existujeDalsieId"):
                break

    return {"units_seen": seen, "companies_kept": kept, "cursor": last_id}


if __name__ == "__main__":
    count = int(sys.argv[1]) if len(sys.argv) > 1 else 200

    async def main():
        result = await ingest(count)
        print(result)
        await close_pool()

    asyncio.run(main())
