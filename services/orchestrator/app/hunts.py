"""The hunt-refill loop: a hunt is a contract for N qualified leads, and this
module is the part that keeps the contract.

Called by the worker every time a lead's research fully settles. Under an
advisory lock (concurrent settles race; exactly one refiller wins, the rest
skip), it counts leads that actually qualified — priority_flag set, meaning
the lens's own threshold was met — and either declares the hunt fulfilled,
refills the next batch from the pool, or declares it exhausted when the pool
is dry, the wallet is empty, or the safety cap is reached. Refill dispatch
reuses dispatch.dispatch_targets, so billing and job semantics are identical
to /orchestrate.

Because the bar is now real, most researched companies will not clear it, and
the loop is sized for that: it over-fetches each round rather than topping up
one company at a time, so a hunt for three converges in a round or two
instead of a dozen sequential waits."""

import logging

from . import dispatch
from .db import get_pool

log = logging.getLogger("anfair.hunts")

# How many companies a hunt may research per lead it was asked for before it
# gives up. Raised from 4 with the qualification bar: at the old bar every
# company counted, so 4 was never reached; at a real bar a hunt has to be
# allowed to look past the first handful. Bounded spend is still guaranteed by
# the credit check in dispatch, which freezes the hunt when the wallet runs out.
REFILL_CAP_MULTIPLIER = 8

# How many companies to research per lead still needed. At a real bar most
# candidates do not qualify (measured yield around one in four), so refilling
# one-for-one would make a hunt for three wait through eight sequential rounds
# of research to finish. Over-fetching converges in one or two. The cap above
# still bounds total spend, and the credit check in dispatch stops it sooner.
REFILL_OVERFETCH = 3

# Qualified means what the Lens says it means. priority_flag is set by scoring
# exactly when priority_score >= the lens threshold, so counting it keeps the
# hunt's promise ("N qualified leads") and the Lens's definition of a good lead
# as one sentence rather than two that disagree.
#
# The bar this replaced was `score > 0 or has a website or has financials`,
# which admitted all 224 leads in the live book while 8 cleared the lens — so a
# hunt for three stopped at the first three companies it touched, whatever they
# scored. A lead still being researched has no flag yet and correctly does not
# count toward the goal.
_QUALIFIED_SQL = """
select count(*) from leads l
where l.hunt_id = $1 and l.priority_flag is not null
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
            batch = min(
                (requested - qualified) * REFILL_OVERFETCH,
                cap - hunt["tried_count"],
            )
            lens = await conn.fetchrow(
                """select id, name, scraper_keys, signal_weights
                   from lenses where id = $1""",
                hunt["lens_id"],
            )
            candidates = await dispatch.select_candidates(
                conn, hunt["org_id"],
                criteria.get("region", "SK"),
                criteria.get("nace_prefixes") or [],
                batch,
                signal_weights=lens["signal_weights"] if lens else None,
                # Refills must target what the hunt was asked for. Older hunts
                # have no region_codes/signals in their criteria and fall back
                # to the previous nationwide behaviour rather than erroring.
                regions=criteria.get("region_codes") or [],
                required_signals=criteria.get("signals") or [],
                cities=criteria.get("cities") or [],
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
