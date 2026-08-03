"""SOURCE gear: capped registeruz.sk ingest -> the companies pool.

Enumerates accounting units via uctovne-jednotky paging (pokracovat-za-id
cursor, persisted in sourcing_state), pulls each unit's detail, keeps active
s.r.o./a.s. entities (pravnaForma 112/121) with an ICO and name, and upserts
them as companies rows tagged source='registeruz_ingest'. Those rows are what
"propose targets" draws from — Anfair bringing its own targets instead of
waiting for pasted ones.

Politeness matches financial_growth: 4 concurrent requests, connect retries.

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
_KEEP_FORMS = {"112", "121"}  # s.r.o., a.s. — the shell-company filter
_DEAD_MARKERS = ("v likvidácii", "v konkurze")


async def _get(client: httpx.AsyncClient, path: str, **params) -> dict:
    resp = await client.get(f"{CRUZ}/{path}", params=params)
    resp.raise_for_status()
    return resp.json()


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

    transport = httpx.AsyncHTTPTransport(retries=2)
    limits = httpx.Limits(max_connections=4)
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

            details = await asyncio.gather(
                *(_get(client, "uctovna-jednotka", id=uid) for uid in ids),
                return_exceptions=True,
            )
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
                    await pool.execute(
                        """insert into companies
                             (country, ico, name, nace_code, region, source, raw)
                           values ('SK', $1, $2, $3, $4, 'registeruz_ingest', $5)
                           on conflict (country, ico) do update
                             set name = excluded.name,
                                 nace_code = excluded.nace_code,
                                 region = excluded.region,
                                 raw = companies.raw || excluded.raw,
                                 updated_at = now()""",
                        detail["ico"], detail["nazovUJ"],
                        detail.get("skNace"), detail.get("kraj"), hints,
                    )
                    kept += 1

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
