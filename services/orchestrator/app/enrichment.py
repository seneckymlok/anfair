"""Pool enrichment: find websites before anybody asks for them.

Website discovery used to happen only during a hunt, which meant the pool
could grow to thousands of companies while almost none of them had a known
site — and a company with no website is a thin lead. Measured on the live
pool: 2 925 companies, 13 with a website. The pool was large and hollow.

This fills it in the background, and two decisions make it affordable.

No language model. website_discovery normally asks the "fast" model to
propose a brand domain, which is worth a credit when a user is waiting for
one company. Spent across thousands of companies nobody has asked about yet
it would exhaust the free tier's daily quota and starve the letters people
are actually waiting for. Heuristics alone cost a DNS lookup that mostly
fails fast, and measured against tender winners they still find 36% of
sites at ~58 companies a minute.

Priority, not breadth. Working alphabetically through the pool would spend
most of its time on micro-companies that genuinely have no web presence
(measured: 0 of 12 at the head of the queue). Companies that won a public
contract come first because they are both the likeliest to have a site and
the likeliest to be hunted; companies with filed statements follow, for the
same reason selection ranks them.

Nothing here is billed. It writes to the shared companies table, not to any
organization's ledger, exactly like the registry ingest it complements.
"""

import asyncio
import logging

from .db import get_pool
from .scrapers.website_discovery import website_discovery

log = logging.getLogger("anfair.enrichment")

_CONCURRENCY = 8

# Companies are picked by how likely they are to repay the lookup. The
# ordering mirrors dispatch.select_candidates, so the pool warms up in the
# order hunts will actually consume it.
_CANDIDATES_SQL = """
select c.country, c.ico, c.name,
       exists (select 1 from procurement_awards a
               where a.country = c.country and a.winner_ico = c.ico) won_award
from companies c
where c.website_checked_at is null
  and c.name !~* 'v likvid|v konkurz'
order by
  won_award desc,
  (coalesce((c.raw->>'statement_count')::int, 0) >= 2) desc,
  -- Oldest in the pool first, so the backfill queues behind the companies
  -- already here rather than ahead of them. See dispatch.select_candidates
  -- for why datumPoslednejUpravy could not be the signal it looked like.
  c.created_at asc
limit $1
"""


async def prefetch_websites(limit: int = 250) -> dict:
    """Discover and record websites for the next `limit` unchecked companies."""
    pool = await get_pool()
    rows = await pool.fetch(_CANDIDATES_SQL, limit)
    if not rows:
        return {"checked": 0, "found": 0}

    gate = asyncio.Semaphore(_CONCURRENCY)

    async def one(row) -> tuple[str, str | None, str | None]:
        async with gate:
            try:
                result = await website_discovery({
                    "country": row["country"],
                    "ico": row["ico"],
                    "name": row["name"],
                    "use_llm": False,
                })
                return row["ico"], result["website_url"], result["verification"]
            except Exception:
                # A company that cannot be checked is left unchecked rather
                # than marked as having no site: website_checked_at stays null
                # so a later pass tries again.
                log.debug("prefetch failed for %s", row["ico"], exc_info=True)
                return row["ico"], None, "__error__"

    results = await asyncio.gather(*(one(r) for r in rows))

    # A null url with a stamped timestamp is a finding: "looked, found
    # nothing". It is what stops selection from offering this company as a
    # web-audit target forever.
    settled = [(ico, url, ver) for ico, url, ver in results if ver != "__error__"]
    if settled:
        await pool.executemany(
            """update companies
               set website_url = coalesce(website_url, $2),
                   website_verification = coalesce(website_verification, $3),
                   website_checked_at = now(),
                   updated_at = now()
               where country = 'SK' and ico = $1""",
            settled,
        )

    found = sum(1 for _, url, _ in settled if url)
    log.info(
        "website prefetch: %d checked, %d found (%d unreachable)",
        len(settled), found, len(results) - len(settled),
    )
    return {"checked": len(settled), "found": found}
