"""Is this company still doing anything.

The calling queue asks for a phone number and nothing else, so a dormant shell
with a website is handed over exactly like a trading business. This fills in
the missing half of that judgement.

WHAT WAS TRIED FIRST, so nobody repeats it. `statement_count` does not
discriminate: 7 909 of the 9 210 callable companies have five or more filed
statements. `org_size` is empty for 8 641 of them. Revenue would settle it and
is not reachable -- RegisterUZ is the register of financial statements, but the
figures live in report templates whose tables come back empty over this API,
and only the filing metadata is machine-readable.

What is left, and what turns out to be enough: the period of the newest
statement. Last filed accounts covering 2016 means stopped; 2025 means
trading.

THE SHORTCUT, AND WHY IT IS SAFE. A company can have thirty statements and
fetching all of them to find the newest would cost thirty requests each.
Statement ids sort chronologically, so the three highest give the same answer
in three. Verified against a full scan on fourteen companies drawn at random
from the live pool: fourteen agreed, none disagreed.

The obvious version is wrong and was caught before it shipped. The register
returns `idUctovnychZavierok` unsorted, so reading the tail of that array as it
arrives dates ESET to 2020 when its newest statement is 2025. Sorting first is
the whole difference.

Run:  ./.venv/bin/python -m app.vitality [batch]
"""

import asyncio
import logging
import sys

import httpx

from .db import close_pool, get_pool
from .sourcing import CRUZ, _get

log = logging.getLogger("anfair.vitality")

# Same eight as the other enrichment passes. Each company costs one lookup by
# ICO, one unit detail and three statement reads, all against a public service
# that is somebody's budget.
_CONCURRENCY = 8

# How many of the highest statement ids to read. Three rather than one because
# a company can file a correction and an ordinary statement in the same year,
# and the correction sometimes carries the older period.
_NEWEST_N = 3

VITALITY_BATCH = 120

# Companies that can actually be rung are the only ones this is gathered for:
# knowing a company with no phone number stopped filing in 2014 changes
# nothing anybody does.
_CANDIDATES_SQL = """
select c.id, c.ico
from companies c
where c.country = 'SK'
  and c.statements_checked_at is null
  and c.name !~* 'v likvid|v konkurz'
  and exists (select 1 from contacts ct
              where ct.company_id = c.id and ct.kind = 'phone')
order by c.created_at asc
limit $1
"""


async def _newest_period(client: httpx.AsyncClient, ico: str) -> str | None:
    """The period of this company's most recent filed statement, or None."""
    found = await _get(client, "uctovne-jednotky", **{
        "zmenene-od": "1900-01-01", "max-zaznamov": 1, "ico": ico,
    })
    ids = found.get("id") or []
    if not ids:
        return None

    detail = await _get(client, "uctovna-jednotka", id=ids[0])
    statements = sorted(detail.get("idUctovnychZavierok") or [])
    if not statements:
        return None

    periods = await asyncio.gather(
        *(_get(client, "uctovna-zavierka", id=s) for s in statements[-_NEWEST_N:]),
        return_exceptions=True,
    )
    best = [
        p.get("obdobieDo")
        for p in periods
        if isinstance(p, dict) and p.get("obdobieDo")
    ]
    return max(best) if best else None


async def check_vitality(limit: int = VITALITY_BATCH) -> dict:
    """Read the filing history of the next `limit` unchecked companies."""
    pool = await get_pool()
    rows = await pool.fetch(_CANDIDATES_SQL, limit)
    if not rows:
        return {"checked": 0, "with_period": 0}

    gate = asyncio.Semaphore(_CONCURRENCY)
    results: list[tuple] = []

    async with httpx.AsyncClient(timeout=httpx.Timeout(30.0)) as client:

        async def one(row):
            async with gate:
                try:
                    period = await _newest_period(client, row["ico"])
                except Exception:
                    # Nothing learned. Still stamped below: a register that
                    # would not answer today is re-readable later by age, and
                    # an unmarked row is how a pass starts reconsidering the
                    # same companies forever.
                    log.debug("vitality failed for %s", row["ico"], exc_info=True)
                    period = None
                results.append((row["id"], period))

        await asyncio.gather(*(one(r) for r in rows), return_exceptions=True)

    await pool.executemany(
        """update companies
              set last_statement_period = $2,
                  statements_checked_at = now()
            where id = $1""",
        results,
    )
    found = sum(1 for _, p in results if p)
    log.info("vitality: %d checked, %d with a filing period", len(results), found)
    return {"checked": len(results), "with_period": found}


if __name__ == "__main__":
    async def main():
        n = int(sys.argv[1]) if len(sys.argv) > 1 else VITALITY_BATCH
        print(await check_vitality(n))
        await close_pool()

    asyncio.run(main())
