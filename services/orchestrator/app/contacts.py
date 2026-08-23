"""Pool enrichment: find the recipient before anybody asks for one.

contact_discovery has always run per lead, and only after that lead qualified
-- dispatch lists it in DEFERRED_UNTIL_QUALIFIED. That was right when the only
consumer was a letter being written for one company somebody had already
chosen: no point reading a site for an address nobody will use.

It is wrong for a queue that hands somebody a company to call. Two or three
page fetches is far too slow to sit in front of, and a queue that offers a
company with no phone number offers homework. So contacts are gathered ahead
of being needed, exactly as enrichment.py already does for websites.

Same three decisions as that module, for the same reasons.

No language model, and none is needed: contact_discovery is regex and
provenance rules over the company's own pages. Nothing here is billed.

Priority, not breadth. A company whose site is already graded weak is the one
somebody will actually be given, so it is read first; the rest follow by pool
age. Reading alphabetically would spend the pass on companies nobody will be
offered for months.

And every company read is marked, found or not. `contacts_checked_at` is
stamped either way, because "we read the site and it prints no address" is an
answer -- and because this codebase has twice paid for a pass that left its
failures unmarked and then reconsidered them forever (see migration 0038, and
the verification attempt counter in 0039).
"""

import asyncio
import logging

from .db import close_pool, get_pool
from .scrapers.contact_discovery import contact_discovery

log = logging.getLogger("anfair.contacts")

# Same eight as enrichment and prequalify. Each company is two or three page
# fetches against a different host, so this is politeness to many small sites
# rather than throughput against one.
_CONCURRENCY = 8

# Companies read per pass. Larger than the website prefetch's batch because
# most sites answer on the first page and the pass is otherwise idle waiting.
CONTACT_BATCH = 150

# Weak sites first: those are the companies a hunt will actually surface, so
# their contact is the one somebody needs. `tech_weak` is prequalify's own
# cheap prior, already computed for the whole graded pool.
_CANDIDATES_SQL = """
select c.id, c.website_url
from companies c
where c.website_url is not null
  and c.contacts_checked_at is null
  and c.name !~* 'v likvid|v konkurz'
order by
  (c.site_signals->>'tech_weak')::boolean desc nulls last,
  c.created_at asc
limit $1
"""

_UPSERT = """
insert into contacts (company_id, kind, value, role, source_kind, source_url,
                      confidence)
values ($1, $2, $3, $4, 'website', $5, $6)
on conflict (company_id, kind, value) do update
  set source_url = excluded.source_url,
      confidence = excluded.confidence,
      updated_at = now()
"""


async def prefetch_contacts(limit: int = CONTACT_BATCH) -> dict:
    """Read the next `limit` unread company sites for an email or a phone."""
    pool = await get_pool()
    rows = await pool.fetch(_CANDIDATES_SQL, limit)
    if not rows:
        return {"checked": 0, "with_phone": 0, "with_email": 0, "found": 0}

    gate = asyncio.Semaphore(_CONCURRENCY)
    found: list[tuple] = []
    per_company: dict[str, dict] = {}

    async def one(row) -> None:
        async with gate:
            try:
                result = await contact_discovery({"url": row["website_url"],
                                                  "country": "SK"})
            except Exception:
                # Nothing learned. The company is still stamped below: a site
                # that cannot be read today is re-readable later by age, and
                # leaving it unmarked is how a pass starts reconsidering the
                # same rows forever.
                log.debug("contacts failed for %s", row["id"], exc_info=True)
                return
            emails = result.get("emails") or []
            phones = result.get("phones") or []
            per_company[str(row["id"])] = {
                "emails": len(emails), "phones": len(phones),
            }
            for e in emails:
                found.append((row["id"], "email", e["value"], e.get("label"),
                              e.get("page"), e.get("confidence", "medium")))
            for p in phones:
                found.append((row["id"], "phone", p["value"], None,
                              p.get("page"), p.get("confidence", "medium")))

    await asyncio.gather(*(one(r) for r in rows), return_exceptions=True)

    if found:
        await pool.executemany(_UPSERT, found)
    # Every row taken from the queue is stamped, read or not.
    await pool.execute(
        "update companies set contacts_checked_at = now() where id = any($1)",
        [r["id"] for r in rows],
    )

    with_phone = sum(1 for v in per_company.values() if v["phones"])
    with_email = sum(1 for v in per_company.values() if v["emails"])
    log.info("contact prefetch: %d read, %d with a phone, %d with an email",
             len(rows), with_phone, with_email)
    return {"checked": len(rows), "with_phone": with_phone,
            "with_email": with_email, "found": len(found)}


if __name__ == "__main__":
    async def main():
        print(await prefetch_contacts())
        await close_pool()

    asyncio.run(main())
