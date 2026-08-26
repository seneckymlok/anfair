"""Revenue and growth for the call queue, not just the library.

`scrapers.financial_growth` only ever ran per lead (scrape_jobs.lead_id), so a
company still sitting in the call queue -- which by construction has no lead
yet, see `next_call` -- had no way to show tržby on its dossier the way a
knižnica lead does. Same shape as vitality.py: read the fact once, keyed on
the company, and write it straight onto `companies`, skipping scrape_jobs and
the per-org credit machinery entirely. Revenue is a fact about the company,
not a billable action taken for one org.

Run:  ./.venv/bin/python -m app.revenue [batch]
"""

import asyncio
import logging
import sys

from .db import close_pool, get_pool
from .scrapers.financial_growth import ScraperError, financial_growth

log = logging.getLogger("anfair.revenue")

# financial_growth() reads a statement, its reports and their templates --
# several requests per company against the same public service vitality.py
# already paces itself against. Lower concurrency and a smaller batch than
# vitality's: this is the heavier of the two reads.
_CONCURRENCY = 4

REVENUE_BATCH = 60

# Same candidate shape as vitality: only companies that can actually be rung,
# and additionally not already known to have stopped filing -- revenue on a
# company that stopped in 2016 is not a number anybody is going to act on.
_CANDIDATES_SQL = """
select c.id, c.ico
from companies c
where c.country = 'SK'
  and c.financial_growth_checked_at is null
  and c.name !~* 'v likvid|v konkurz'
  and not (
    c.statements_checked_at is not null
    and coalesce(c.last_statement_period, '0000') < '2023'
  )
  and exists (select 1 from contacts ct
              where ct.company_id = c.id and ct.kind = 'phone')
order by c.created_at asc
limit $1
"""


async def check_revenue(limit: int = REVENUE_BATCH) -> dict:
    """Read revenue growth for the next `limit` unchecked companies."""
    pool = await get_pool()
    rows = await pool.fetch(_CANDIDATES_SQL, limit)
    if not rows:
        return {"checked": 0, "found": 0}

    gate = asyncio.Semaphore(_CONCURRENCY)
    results: list[tuple] = []

    async def one(row):
        async with gate:
            fields = (None, None, None, None, None, None)
            try:
                r = await financial_growth({"country": "SK", "ico": row["ico"]})
                fields = (
                    r.get("revenue_current_year"),
                    r.get("revenue_previous_year"),
                    r.get("revenue_growth_pct"),
                    r.get("period"),
                    r.get("profit_current_year"),
                    r.get("profit_previous_year"),
                )
            except ScraperError:
                # No structured filing to read (PDF-only, no prior period).
                # Still a checked, honest miss -- stamped below either way.
                pass
            except Exception:
                log.debug("revenue failed for %s", row["ico"], exc_info=True)
            results.append((row["id"], *fields))

    await asyncio.gather(*(one(r) for r in rows), return_exceptions=True)

    await pool.executemany(
        """update companies
              set revenue_current_year = $2,
                  revenue_previous_year = $3,
                  revenue_growth_pct = $4,
                  revenue_period = $5,
                  profit_current_year = $6,
                  profit_previous_year = $7,
                  financial_growth_checked_at = now()
            where id = $1""",
        results,
    )
    found = sum(1 for _, cur, *_ in results if cur is not None)
    log.info("revenue: %d checked, %d with a figure", len(results), found)
    return {"checked": len(results), "found": found}


if __name__ == "__main__":
    async def main():
        n = int(sys.argv[1]) if len(sys.argv) > 1 else REVENUE_BATCH
        print(await check_revenue(n))
        await close_pool()

    asyncio.run(main())
