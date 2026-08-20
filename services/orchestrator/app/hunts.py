"""The hunt-refill loop: a hunt is a contract for N qualified leads, and this
module is the part that keeps the contract.

Called by the worker every time a lead's research fully settles. Under an
advisory lock (concurrent settles race; exactly one refiller wins, the rest
skip), it counts qualified leads — score > 0, or a verified website, or filed
financials — and either declares the hunt fulfilled, refills the next batch
from the pool, or declares it exhausted when the pool is dry or the safety
cap (4x requested) is reached. Refill dispatch reuses dispatch.dispatch_targets,
so billing and job semantics are identical to /orchestrate."""

import logging

from . import dispatch
from .db import get_pool

log = logging.getLogger("anfair.hunts")

REFILL_CAP_MULTIPLIER = 4

_QUALIFIED_SQL = """
select count(*) from leads l
join companies c on c.id = l.company_id
where l.hunt_id = $1
  and (
    l.priority_score > 0
    or c.website_url is not null
    or exists (select 1 from scrape_jobs j
               where j.lead_id = l.id
                 and j.scraper_key = 'financial_growth'
                 and j.status = 'succeeded')
  )
"""


async def check_and_refill(lead_id) -> None:
    """Evaluate the settled lead's hunt; refill, fulfill, or exhaust."""
    pool = await get_pool()
    hunt = await pool.fetchrow(
        """select h.id, h.org_id, h.lens_id, h.requested_count, h.criteria,
                  h.tried_count
           from hunts h join leads l on l.hunt_id = h.id
           where l.id = $1 and h.status = 'active' and h.criteria is not null""",
        lead_id,
    )
    if hunt is None:
        return

    async with pool.acquire() as conn:
        async with conn.transaction():
            # One refiller at a time per org, not just per hunt: refilling
            # shares the same candidate pool as every other hunt and as a
            # fresh /orchestrate call for this org (dispatch.lock_org_dispatch
            # takes the same lock there), so this must serialize against both,
            # not only against a second settle of this same hunt. Losers
            # simply skip — a later settle re-evaluates.
            locked = await conn.fetchval(
                "select pg_try_advisory_xact_lock(hashtext($1::text))",
                str(hunt["org_id"]),
            )
            if not locked:
                return

            pending = await conn.fetchval(
                """select count(*) from scrape_jobs j
                   join leads l on l.id = j.lead_id
                   where l.hunt_id = $1 and j.status in ('queued', 'running')""",
                hunt["id"],
            )
            if pending:
                return  # research still in flight; a later settle re-evaluates

            qualified = await conn.fetchval(_QUALIFIED_SQL, hunt["id"])
            requested = hunt["requested_count"]

            if qualified >= requested:
                await conn.execute(
                    """update hunts set status = 'fulfilled', updated_at = now()
                       where id = $1""",
                    hunt["id"],
                )
                log.info(
                    "hunt %s fulfilled: %d/%d qualified after %d tried",
                    hunt["id"], qualified, requested, hunt["tried_count"],
                )
                return

            cap = requested * REFILL_CAP_MULTIPLIER
            if hunt["tried_count"] >= cap:
                await conn.execute(
                    """update hunts set status = 'exhausted', updated_at = now()
                       where id = $1""",
                    hunt["id"],
                )
                log.info(
                    "hunt %s exhausted at cap: %d/%d qualified after %d tried",
                    hunt["id"], qualified, requested, hunt["tried_count"],
                )
                return

            criteria = hunt["criteria"] or {}
            batch = min(requested - qualified, cap - hunt["tried_count"])
            candidates = await dispatch.select_candidates(
                conn, hunt["org_id"],
                criteria.get("region", "SK"),
                criteria.get("nace_prefixes") or [],
                batch,
            )
            if not candidates:
                await conn.execute(
                    """update hunts set status = 'exhausted', updated_at = now()
                       where id = $1""",
                    hunt["id"],
                )
                log.info(
                    "hunt %s exhausted: pool dry at %d/%d qualified",
                    hunt["id"], qualified, requested,
                )
                return

            lens = await conn.fetchrow(
                "select id, name, scraper_keys from lenses where id = $1",
                hunt["lens_id"],
            )
            stats = await dispatch.dispatch_targets(
                conn, hunt["org_id"], lens, candidates, hunt_id=hunt["id"],
            )
            log.info(
                "hunt %s refilled: +%d companies (%d/%d qualified, %d tried)",
                hunt["id"], stats["leads_created"], qualified, requested,
                hunt["tried_count"] + len(candidates),
            )
            if stats["stopped_early"]:
                # Out of credits mid-refill: freeze the hunt rather than spin.
                await conn.execute(
                    """update hunts set status = 'exhausted', updated_at = now()
                       where id = $1""",
                    hunt["id"],
                )
