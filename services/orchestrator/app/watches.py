"""Standing watches: the part that works while nobody is looking.

A hunt answers "who should I write to". A watch answers "tell me when somebody
becomes worth writing to", and the difference is entirely in what it selects.
Re-running a hunt on a schedule would grind through the same pool forever and
bill for the privilege. A watch instead asks a strictly narrower question:

    which companies matching my criteria won a public contract since I last
    looked?

That keeps it quiet on a quiet day, and the quiet is correct rather than a
malfunction. It also means every lead a watch produces arrives with its reason
already attached, because the award that triggered it is the same award the
letter opens with.

Three brakes, because this spends money unattended: a per-watch daily cap, the
org's own do-not-contact list (enforced inside dispatch), and the wallet, which
stops dispatch the moment it cannot pay for a job.
"""

import logging
from datetime import datetime, timedelta, timezone

from . import dispatch
from .db import get_pool

log = logging.getLogger("anfair.watches")

# Every sweep looks back a fixed window rather than "since I last ran".
#
# The since-last-run form looked tidier and was quietly fragile: a watch whose
# first sweep landed before the industry codes were filled in burned its
# window and never reconsidered those companies. Downtime, a clock skew or any
# enrichment that arrives late does the same thing, and each failure is silent
# because an empty sweep looks exactly like a quiet day.
#
# A fixed window cannot lose anything that way, and it costs nothing to
# re-examine: a company the org already has as a lead is excluded by the query
# itself, so a repeat sighting produces no duplicate, and the daily cap bounds
# the volume regardless. last_run_at survives as reporting, not as logic.
TRIGGER_WINDOW_DAYS = 7


async def _due_watches(conn) -> list:
    return await conn.fetch(
        """select w.id, w.org_id, w.lens_id, w.prompt, w.criteria,
                  w.max_leads_per_day, w.last_run_at
           from watches w
           where w.status = 'active'
           order by w.last_run_at nulls first"""
    )


async def _leads_today(conn, watch_id) -> int:
    return await conn.fetchval(
        """select count(*) from leads
           where watch_id = $1 and created_at >= current_date""",
        watch_id,
    )


async def _triggered_candidates(
    conn, watch, since: datetime, limit: int
) -> list[dict]:
    """Companies that won a contract since `since`, match the watch, and this
    org has never touched.

    The award is the trigger, so it is an inner join rather than a ranking
    hint: a company with no new award is not a candidate at all, however
    attractive it otherwise looks."""
    criteria = watch["criteria"] or {}
    params: list = [watch["org_id"], criteria.get("region", "SK"), since, limit]
    nace_clause = ""
    prefixes = criteria.get("nace_prefixes") or []
    if prefixes:
        params.insert(3, [f"{p.rstrip('%')}%" for p in prefixes])
        nace_clause = "and c.nace_code like any($4)"

    rows = await conn.fetch(
        f"""select distinct c.country, c.ico, c.name
            from companies c
            join procurement_awards a
              on a.country = c.country and a.winner_ico = c.ico
            where c.country = $2
              and a.publication_date >= $3::date
              and c.name !~* 'v likvid|v konkurz'
              {nace_clause}
              and not exists (select 1 from leads l
                              where l.org_id = $1 and l.company_id = c.id)
              and not exists (select 1 from do_not_contact d
                              where d.org_id = $1 and d.company_id = c.id)
            order by c.name
            limit ${len(params)}""",
        *params,
    )
    return [dict(r) for r in rows]


async def run_watch(watch) -> dict:
    """Evaluate one watch. Returns what it did, for the scheduler's log."""
    pool = await get_pool()
    now = datetime.now(timezone.utc)
    since = now - timedelta(days=TRIGGER_WINDOW_DAYS)

    async with pool.acquire() as conn:
        async with conn.transaction():
            # One evaluator per watch: two schedulers must not both dispatch
            # the same newly-won company.
            locked = await conn.fetchval(
                "select pg_try_advisory_xact_lock(hashtext($1::text))",
                f"watch:{watch['id']}",
            )
            if not locked:
                return {"skipped": "locked"}

            remaining = watch["max_leads_per_day"] - await _leads_today(
                conn, watch["id"]
            )
            if remaining <= 0:
                # The cap is spent, but the clock still moves: not advancing
                # last_run_at would replay today's awards again tomorrow.
                await conn.execute(
                    "update watches set last_run_at = $2, updated_at = now() where id = $1",
                    watch["id"], now,
                )
                return {"capped": True}

            candidates = await _triggered_candidates(
                conn, watch, since, remaining
            )
            if not candidates:
                await conn.execute(
                    "update watches set last_run_at = $2, updated_at = now() where id = $1",
                    watch["id"], now,
                )
                return {"candidates": 0}

            lens = await conn.fetchrow(
                "select id, name, scraper_keys from lenses where id = $1",
                watch["lens_id"],
            )
            stats = await dispatch.dispatch_targets(
                conn, watch["org_id"], lens, candidates, watch_id=watch["id"],
            )
            await conn.execute(
                """update watches
                   set last_run_at = $2,
                       leads_created = leads_created + $3,
                       updated_at = now()
                   where id = $1""",
                watch["id"], now, stats["leads_created"],
            )
            log.info(
                "watch %s: %d new companies dispatched (%s)",
                watch["id"], stats["leads_created"], watch["prompt"][:60],
            )
            return {
                "candidates": len(candidates),
                "leads_created": stats["leads_created"],
                "stopped_early": stats["stopped_early"],
            }


async def sweep() -> dict:
    """Evaluate every active watch. Called by the scheduler."""
    pool = await get_pool()
    async with pool.acquire() as conn:
        watches = await _due_watches(conn)

    created = 0
    evaluated = 0
    for watch in watches:
        try:
            outcome = await run_watch(watch)
        except Exception:
            # One broken watch must not stop the others.
            log.exception("watch %s failed", watch["id"])
            continue
        evaluated += 1
        created += outcome.get("leads_created", 0)
    return {"watches": evaluated, "leads_created": created}
