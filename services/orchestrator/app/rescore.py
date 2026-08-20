"""Replay scoring over leads already researched.

Scores are stored, not derived on read, so changing a lens's signal weights
leaves every existing lead carrying a number computed under the old ones — and
a priority_flag that no longer agrees with its own lens. That matters beyond
tidiness: the hunt goal counts flags, and the dashboard sorts and tiers on
score, so a stale book misreports both.

This recomputes from the scrape results already in the database. No scraper
runs, no model is called, nothing is billed — scoring.score_lead reads the
stored per-scraper results and the standing procurement feed, exactly as it
does when a job settles.

Run:  ./.venv/bin/python -m app.rescore            (every lead)
      ./.venv/bin/python -m app.rescore <org_uuid> (one organization)
"""

import asyncio
import logging
import sys

from . import scoring
from .db import close_pool, get_pool

log = logging.getLogger("anfair.rescore")


async def rescore(org_id: str | None = None) -> dict:
    pool = await get_pool()
    # Only leads whose research actually settled: a lead with jobs still in
    # flight gets scored by the worker when they finish, and scoring it here
    # would write a number from half its evidence.
    rows = await pool.fetch(
        """select l.id from leads l
           where ($1::uuid is null or l.org_id = $1::uuid)
             and not exists (select 1 from scrape_jobs j
                             where j.lead_id = l.id
                               and j.status in ('queued', 'running'))
           order by l.created_at""",
        org_id,
    )

    changed = qualified = 0
    for row in rows:
        before = await pool.fetchrow(
            "select priority_score, priority_flag from leads where id = $1",
            row["id"],
        )
        after = await scoring.score_lead(row["id"])
        if after is None:
            continue  # lens deleted from under the lead; leave it untouched
        if after["score"] != before["priority_score"]:
            changed += 1
        if after["flag"] is not None:
            qualified += 1

    return {"leads_seen": len(rows), "scores_changed": changed,
            "now_qualifying": qualified}


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    target = sys.argv[1] if len(sys.argv) > 1 else None

    async def main():
        try:
            print(await rescore(target))
        finally:
            await close_pool()

    asyncio.run(main())
