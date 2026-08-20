"""The job worker: polls scrape_jobs, executes scrapers, enforces output schemas.

Claiming is a single atomic UPDATE over a FOR UPDATE SKIP LOCKED subquery, so
any number of worker processes can run concurrently without ever taking the
same job or holding row locks for the duration of a scrape.

Failure contract (matches docs/BILLING.md): if a job that was paid for
(credits_deducted) fails for any reason — scraper exception, output failing the
registry's schema, unknown scraper key — the worker refunds exactly that job's
action and records the error on the row. A user never pays for a call that
produced nothing usable.
"""

import asyncio
import logging

from jsonschema import ValidationError, validate

from . import credits, dispatch, hunts, rag, scoring, telemetry
from .config import get_settings
from .db import get_pool
from .scrapers import SCRAPERS

log = logging.getLogger("anfair.worker")

_CLAIM_SQL = """
update scrape_jobs set status = 'running', started_at = now()
where id in (
  select id from scrape_jobs
  where status = 'queued'
  order by created_at
  limit $1
  for update skip locked
)
returning id, org_id, lead_id, scraper_key, params
"""


async def _output_schema(scraper_key: str) -> dict | None:
    pool = await get_pool()
    return await pool.fetchval(
        "select output_schema from scraper_registry where key = $1", scraper_key
    )


async def _finish(job_id, status: str, *, result: dict | None = None, error: str | None = None):
    pool = await get_pool()
    await pool.execute(
        """update scrape_jobs
           set status = $2, result = $3, error = $4, finished_at = now()
           where id = $1""",
        job_id, status, result, error,
    )


async def _refund_if_paid(job) -> None:
    pool = await get_pool()
    paid = await pool.fetchval(
        "select credits_deducted from scrape_jobs where id = $1", job["id"]
    )
    if paid:
        await credits.refund(
            job["org_id"], f"scrape.{job['scraper_key']}", "scrape_job", job["id"]
        )


async def run_job(job) -> None:
    """Execute one claimed job, then rescore its lead once no sibling jobs
    remain queued/running — scoring uses whatever succeeded, so it runs after
    failures too. A settled lead also triggers its hunt's goal check: refill
    from the pool when the hunt is still short of requested_count."""
    telemetry.bind(
        org_id=job["org_id"],
        lead_id=job["lead_id"],
        purpose=f"scrape:{job['scraper_key']}",
    )
    try:
        await _execute_job(job)
    finally:
        try:
            scored = await scoring.score_if_complete(job["lead_id"])
        except Exception:
            scored = None
            log.exception("scoring failed for lead %s", job["lead_id"])
        if scored is not None:
            # Enrichment the lead has now earned, before the hunt is asked
            # whether it is finished: these jobs make the lead pending again,
            # so check_and_refill would otherwise declare a hunt fulfilled and
            # then see fresh work appear under it.
            if scored.get("flag") is not None:
                try:
                    await _enqueue_post_qualification(job)
                except Exception:
                    log.exception(
                        "post-qualification enqueue failed for lead %s",
                        job["lead_id"],
                    )
            try:
                await hunts.check_and_refill(job["lead_id"])
            except Exception:
                log.exception("hunt refill failed for lead %s", job["lead_id"])


async def _enqueue_post_qualification(job) -> None:
    """Run the deferred, qualification-gated scrapers for a lead that just
    cleared its lens threshold.

    Contact discovery is held back during research (see
    dispatch.DEFERRED_UNTIL_QUALIFIED) because nothing is scored from it. This
    is the moment it pays: the lead is one we intend to write to, so it needs
    an address.

    Exactly once, and the guard has to be atomic to manage it. A lead's last
    few scrape jobs finish inside the same worker batch, so two of them can see
    "nothing pending" together, score together, and arrive here together; a
    plain read-then-insert lets both pass and bills the address twice. Worse,
    finishing a contact job settles the lead again, which scores it again,
    which arrives back here with the same flag still set — an unguarded version
    would queue one every couple of seconds forever. Hence the per-lead
    advisory lock around check-and-insert: the loser of the race waits, then
    sees the committed row and does nothing.

    Billing follows the same contract as dispatch: the job row exists before
    its deduction, and insufficient credits deletes the row rather than leaving
    orphan spend."""
    pool = await get_pool()
    row = await pool.fetchrow(
        """select l.lens_id, ln.scraper_keys, c.website_url
           from leads l
           join lenses ln on ln.id = l.lens_id
           join companies c on c.id = l.company_id
           where l.id = $1""",
        job["lead_id"],
    )
    if row is None:
        return

    for key in dispatch.DEFERRED_UNTIL_QUALIFIED:
        if key not in (row["scraper_keys"] or []) or key not in SCRAPERS:
            continue
        # Every deferred scraper reads a website; without one there is nothing
        # to read and no reason to charge for the attempt.
        if not row["website_url"]:
            continue

        async with pool.acquire() as conn:
            async with conn.transaction():
                await conn.execute(
                    "select pg_advisory_xact_lock(hashtext($1::text))",
                    f"deferred:{job['lead_id']}:{key}",
                )
                already = await conn.fetchval(
                    """select 1 from scrape_jobs
                       where lead_id = $1 and scraper_key = $2 limit 1""",
                    job["lead_id"], key,
                )
                if already:
                    job_id = None
                else:
                    job_id = await conn.fetchval(
                        """insert into scrape_jobs
                             (org_id, lead_id, scraper_key, params,
                              credits_deducted)
                           values ($1, $2, $3, $4, false)
                           returning id""",
                        job["org_id"], job["lead_id"], key,
                        {"url": row["website_url"]},
                    )
        if job_id is None:
            continue

        try:
            await credits.deduct(
                job["org_id"], f"scrape.{key}", "scrape_job", job_id
            )
        except credits.InsufficientCredits:
            await pool.execute("delete from scrape_jobs where id = $1", job_id)
            log.info(
                "%s for qualified lead %s dropped: insufficient credits",
                key, job["lead_id"],
            )
            continue
        await pool.execute(
            "update scrape_jobs set credits_deducted = true where id = $1", job_id
        )


async def _execute_job(job) -> None:
    key = job["scraper_key"]
    scraper = SCRAPERS.get(key)
    if scraper is None:
        await _finish(job["id"], "failed", error=f"scraper not implemented: {key}")
        await _refund_if_paid(job)
        return

    try:
        result = await scraper(job["params"] or {})
    except Exception as exc:  # any scraper failure fails the job, never the worker
        log.warning("job %s (%s) failed: %s", job["id"], key, exc)
        # Some exceptions (httpx timeouts among them) stringify to "", which
        # would record a failure with no cause; always keep the type name.
        await _finish(
            job["id"], "failed", error=f"{type(exc).__name__}: {exc}"[:1000]
        )
        await _refund_if_paid(job)
        return

    schema = await _output_schema(key)
    if schema is not None:
        try:
            validate(result, schema)
        except ValidationError as exc:
            await _finish(
                job["id"], "failed",
                error=f"output failed schema validation: {exc.message}"[:1000],
            )
            await _refund_if_paid(job)
            return

    await _finish(job["id"], "succeeded", result=result)

    if key in ("contact_discovery", "registry_lookup"):
        # Contacts are the product of two different scrapers, so they are
        # persisted here rather than in either one. Never fails the job that
        # produced them: the result is already stored and scored.
        try:
            await _persist_contacts(job, result)
        except Exception:
            log.exception("contact persistence failed for lead %s", job["lead_id"])

    if key == "website_discovery":
        # Never fails the (already succeeded) discovery job; a broken
        # follow-up enqueue is logged, not propagated.
        try:
            await _after_website_discovery(job, result)
        except Exception:
            log.exception(
                "website_discovery follow-up enqueue failed for lead %s",
                job["lead_id"],
            )


async def _persist_contacts(job, result: dict) -> None:
    """Fold a scraper's contact findings onto the shared company row.

    Contacts live on the company, not the lead: an address found once is known
    to every organization that ever looks at that company, exactly like a
    discovered website. Re-running a scraper must not multiply rows, hence the
    upsert on (company_id, kind, value)."""
    pool = await get_pool()
    company_id = await pool.fetchval(
        "select company_id from leads where id = $1", job["lead_id"]
    )
    if company_id is None:
        return

    rows: list[tuple] = []
    for email in result.get("emails") or []:
        rows.append((
            "email", email["value"], email.get("label"), "website",
            email.get("page"), email.get("confidence") or "medium",
        ))
    for phone in result.get("phones") or []:
        rows.append((
            "phone", phone["value"], None, "website",
            phone.get("page"), phone.get("confidence") or "medium",
        ))
    for person in result.get("statutory_bodies") or []:
        # The official register is the strongest source there is for a name.
        rows.append((
            "person", person["name"], person.get("role"), "rpo",
            "https://rpo.statistics.sk", "high",
        ))

    for kind, value, role, source_kind, source_url, confidence in rows:
        await pool.execute(
            """insert into contacts
                 (company_id, kind, value, role, source_kind, source_url,
                  confidence)
               values ($1, $2, $3, $4, $5, $6, $7)
               on conflict (company_id, kind, value) do update
                 set role = coalesce(excluded.role, contacts.role),
                     confidence = excluded.confidence,
                     source_url = coalesce(excluded.source_url,
                                           contacts.source_url),
                     updated_at = now()""",
            company_id, kind, value, role, source_kind, source_url, confidence,
        )


async def _after_website_discovery(job, result: dict) -> None:
    """Persist the verified url onto the shared company row, then enqueue (and
    bill) the url-dependent scrapers this hunt asked for. Runs before the
    lead's completion check in run_job, so scoring waits for the follow-ups.

    A no-result discovery (website_url null) still stamps website_checked_at —
    "we looked and found nothing verifiable" is itself information."""
    pool = await get_pool()
    url = result.get("website_url")
    await pool.execute(
        """update companies c
           set website_url = coalesce(c.website_url, $2),
               website_verification = coalesce(c.website_verification, $3),
               website_checked_at = now()
           from leads l
           where l.id = $1 and c.id = l.company_id""",
        job["lead_id"], url, result.get("verification"),
    )
    if not url:
        return

    for key in (job["params"] or {}).get("follow_up_scrapers", []):
        if key not in SCRAPERS:
            continue
        job_id = await pool.fetchval(
            """insert into scrape_jobs
                 (org_id, lead_id, scraper_key, params, credits_deducted)
               values ($1, $2, $3, $4, false)
               returning id""",
            job["org_id"], job["lead_id"], key, {"url": url},
        )
        try:
            await credits.deduct(
                job["org_id"], f"scrape.{key}", "scrape_job", job_id
            )
        except credits.InsufficientCredits:
            await pool.execute("delete from scrape_jobs where id = $1", job_id)
            log.info(
                "follow-up %s for lead %s dropped: insufficient credits",
                key, job["lead_id"],
            )
            continue
        await pool.execute(
            "update scrape_jobs set credits_deducted = true where id = $1", job_id
        )


_CLAIM_DRAFTS_SQL = """
update draft_jobs set status = 'running', started_at = now()
where id in (
  select id from draft_jobs
  where status = 'queued'
  order by created_at
  limit $1
  for update skip locked
)
returning id, org_id, lead_id, credits_deducted
"""


async def run_draft_job(job) -> None:
    """Produce one letter. The credits were taken at enqueue; both come back
    if the chain cannot produce anything, matching the scrape contract that a
    user never pays for output they did not get.

    A validation failure is NOT a failure here: the chain deliberately falls
    back to the deterministic template and marks the lead for manual review,
    which is a delivered letter and stays charged."""
    telemetry.bind(
        org_id=job["org_id"], lead_id=job["lead_id"], purpose="draft"
    )
    pool = await get_pool()
    try:
        lens_instructions = await pool.fetchval(
            """select l.prompt_template
               from leads ld join lenses l on l.id = ld.lens_id
               where ld.id = $1""",
            job["lead_id"],
        )
        if lens_instructions is None:
            raise RuntimeError("lead or lens missing")
        outcome = await rag.draft_with_validation(job["lead_id"], lens_instructions)
    except Exception as exc:
        log.exception("draft job %s failed", job["id"])
        await pool.execute(
            """update draft_jobs
               set status = 'failed', error = $2, finished_at = now()
               where id = $1""",
            job["id"], f"{type(exc).__name__}: {exc}"[:1000],
        )
        if job["credits_deducted"]:
            for action in ("ai.draft_step_b", "ai.validate_step_c"):
                await credits.refund(
                    job["org_id"], action, "lead", job["lead_id"]
                )
        return

    await pool.execute(
        """update draft_jobs
           set status = 'succeeded', draft_id = $2, finished_at = now()
           where id = $1""",
        job["id"], outcome.draft_id,
    )


# A job claimed by a worker that then dies (deploy, crash, laptop closed)
# stays 'running' forever, and the user watches a spinner that will never
# resolve. Nothing else notices: the row is claimed, so no other worker takes
# it. Anything older than this with no finish is presumed orphaned and
# requeued. The bound is generous on purpose — a draft can legitimately sit in
# 429 backoff for a couple of minutes — and the work is safely repeatable,
# since credits were charged at enqueue and are refunded only on final failure.
STALE_AFTER = "10 minutes"

_RECOVER_SQL = """
update {table} set status = 'queued', started_at = null
where status = 'running' and started_at < now() - interval '{interval}'
returning id
"""


async def recover_stale_jobs() -> int:
    pool = await get_pool()
    recovered = 0
    for table in ("scrape_jobs", "draft_jobs"):
        rows = await pool.fetch(
            _RECOVER_SQL.format(table=table, interval=STALE_AFTER)
        )
        if rows:
            log.warning(
                "requeued %d stale %s left running by a dead worker",
                len(rows), table,
            )
            recovered += len(rows)
    return recovered


async def poll_once(batch_size: int | None = None) -> int:
    """Claim and run up to batch_size scrape jobs and draft jobs; returns how
    many were claimed in total.

    Drafts are claimed one at a time: each is two model calls that the LLM
    port already paces per model, so claiming a batch would only build a
    queue inside this process instead of leaving the rows visible as 'queued'
    to the user watching them arrive."""
    settings = get_settings()
    pool = await get_pool()
    jobs = await pool.fetch(_CLAIM_SQL, batch_size or settings.worker_batch_size)
    drafts = await pool.fetch(_CLAIM_DRAFTS_SQL, 1)
    if jobs or drafts:
        await asyncio.gather(
            *(run_job(job) for job in jobs),
            *(run_draft_job(job) for job in drafts),
        )
    return len(jobs) + len(drafts)


async def run_forever() -> None:
    settings = get_settings()
    log.info("worker loop started (poll every %.1fs)", settings.worker_poll_interval_seconds)
    # On start, adopt whatever the previous process died holding. Restarting
    # is the common case (a deploy, a local restart), so this runs before the
    # first poll rather than waiting for the periodic sweep below.
    try:
        await recover_stale_jobs()
    except Exception:
        log.exception("stale job recovery failed at startup; continuing")

    since_sweep = 0.0
    while True:
        try:
            claimed = await poll_once()
        except Exception:
            log.exception("worker poll failed; continuing")
            claimed = 0
        if claimed == 0:
            await asyncio.sleep(settings.worker_poll_interval_seconds)
            since_sweep += settings.worker_poll_interval_seconds
            # A worker that dies while its peer keeps running would otherwise
            # leave orphans until the next restart.
            if since_sweep >= 120:
                since_sweep = 0.0
                try:
                    await recover_stale_jobs()
                except Exception:
                    log.exception("stale job recovery failed; continuing")
