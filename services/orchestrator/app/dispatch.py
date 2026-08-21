"""Candidate selection and job dispatch, shared by /orchestrate and the
worker's hunt-refill loop.

Selection is ranked, not random, and the ranking is built from the Lens's own
signals rather than from generic proxies. The pool accumulates knowledge over
time — websites discovered by enrichment, homepage evidence graded by
prequalify, statement counts recorded at ingest, tender wins from the standing
feed — and selection spends exactly the part of it the Lens is about to score:
a lens weighting tech_failure ranks companies already known to have a weak
site; one weighting ad_spend ranks companies already known to run ads; one
weighting their absence ranks the confidently-quiet ones. Heaviest signal
first, so the evidence that matters most to this Lens breaks ties first.

That ordering is why a hunt can promise a real bar. Ranked blind, 3.6% of
researched companies cleared their lens and a hunt for three returned three
weak leads; ranked on evidence the pool already holds, the candidates most
likely to qualify are researched first, and the goal is reachable inside the
refill cap.

Priors are priors. prequalify cannot run Lighthouse and cannot see into a tag
manager, so `tech_weak` false means "no cheap evidence", not "healthy", and
selection treats every unknown as merely unranked rather than excluded. The
per-lead scrapers still decide the score; a bad prior costs a candidate slot,
never a wrong lead.

Region is part of that too, and was the most conspicuous thing missing:
`companies.region` is populated for 100 799 of 101 005 rows as NUTS codes and
selection never looked at it, so "agencies in Bratislava" was unanswerable
against data the pool already held. City-level still is — `municipality` is
empty for every row — which is why the interface offers regions and not towns.

Companies the pool already knows to be fully thin (web checked and none, fewer
than two statements) are excluded outright — researching them again buys
nothing.
"""

import logging

from . import credits
from .db import get_pool
from .scrapers import SCRAPERS, URL_SCRAPERS

log = logging.getLogger("anfair.dispatch")

# Scrapers held back until a lead has actually qualified.
#
# Contact discovery is enrichment, not evidence: no signal is scored from it,
# so running it during research spends two credits on every company to collect
# addresses for the roughly three in four that will never be written to. The
# worker enqueues it once scoring sets priority_flag, which is the first moment
# the answer is worth having. Everything that *is* scored still runs up front —
# a lead cannot be judged on evidence that was never gathered.
DEFERRED_UNTIL_QUALIFIED = ("contact_discovery",)

# How each scored signal is guessed at, cheaply, from what the pool already
# knows — used only to order candidates, never to score them. A signal absent
# from this map (active_and_incorporated) has no useful prior: the registry
# ingest already keeps only active s.r.o./a.s., so every company in the pool
# would rank identically on it.
#
# `nulls last` throughout: a company nobody has graded yet ranks below one with
# positive evidence and above one with evidence against, which is the honest
# place for an unknown.
_SIGNAL_RANKING = {
    "tech_failure":
        "((c.site_signals->>'tech_weak')::boolean) desc nulls last",
    "ad_spend":
        "((c.site_signals->>'has_ads')::boolean) desc nulls last",
    # Confident quiet only: a site whose tags are behind a tag manager or a
    # consent gate is not evidence of absence (see prequalify).
    "no_ad_spend":
        "((c.site_signals->>'has_ads')::boolean is false"
        " and (c.site_signals->>'ads_uncertain')::boolean is false)"
        " desc nulls last",
    # Two filed statements are what make year-over-year growth measurable at
    # all; without them the signal cannot pass however well the company is
    # doing.
    "financial_growth":
        "(coalesce((c.raw->>'statement_count')::int, 0) >= 2) desc nulls last",
    # Timing, not condition: a company the state has just paid has budget and
    # a deadline now.
    "recent_award":
        "(select max(a.publication_date) from procurement_awards a"
        "   where a.country = c.country and a.winner_ico = c.ico"
        "     and a.publication_date >= current_date - 180) desc nulls last",
}


# Tie-break among signals a lens weights equally — which the system lenses do
# deliberately (three strong signals at 30 each). Ordered by how selective the
# prior is, rarest first: a fresh tender win separates a handful of companies
# from the pool, while "has filed two statements" is true of 93 000 of them and
# separates almost nobody. Sorting the sharpest discriminator first puts the
# genuinely promising candidates at the front of the batch.
#
# jsonb cannot carry this: Postgres normalises object key order, so the order
# weights were written in does not survive the round trip. This list is the
# decision.
_RANKING_TIEBREAK = (
    "recent_award",
    "tech_failure",
    "no_ad_spend",
    "ad_spend",
    "financial_growth",
    "active_and_incorporated",
)


def _ranking_terms(signal_weights: dict | None) -> list[str]:
    """ORDER BY fragments for a lens's signals, heaviest first, ties broken by
    _RANKING_TIEBREAK.

    Only keys present in _SIGNAL_RANKING produce SQL, and the fragments are
    fixed literals, so a lens row cannot inject anything here however its
    weights were written."""
    weights = signal_weights or {}

    def sort_key(item):
        key, weight = item
        order = (
            _RANKING_TIEBREAK.index(key)
            if key in _RANKING_TIEBREAK
            else len(_RANKING_TIEBREAK)
        )
        return (-weight, order)

    ranked = sorted(
        ((k, int(v)) for k, v in weights.items() if k in _SIGNAL_RANKING),
        key=sort_key,
    )
    return [_SIGNAL_RANKING[k] for k, _ in ranked]


async def lock_org_dispatch(conn, org_id) -> None:
    """Serialize candidate selection + lead creation for one org.

    select_candidates and the leads insert are two separate statements, not
    one atomic operation. Without this lock, two dispatches for the same org
    running close together (a fresh /orchestrate call landing while a hunt's
    refill is still in flight, or simply two hunts submitted seconds apart)
    can both select the same next-best companies before either commits its
    leads. The loser's insert then hits the (org_id, company_id, lens_id)
    conflict, silently reuses the winner's lead row, and never attaches its
    own hunt_id to anything — a hunt stuck 'active' forever with a goal it
    can never be told it met. Blocking (not try-lock) on purpose: a queued
    request should simply wait its turn, not be dropped."""
    await conn.execute("select pg_advisory_xact_lock(hashtext($1::text))", str(org_id))


# A city filter is a prefix match, not an equality test. The register stores
# "Bratislava - mestská časť Nové Mesto", so `municipality = 'Bratislava'`
# matches nothing while `municipality_folded like 'bratislav%'` matches all
# seventeen boroughs -- which is what a person naming the city means. Folding
# happens on both sides through taxonomy.fold; see migration 0036.
def _city_clause(cities: list[str] | None, params: list) -> str:
    if not cities:
        return ""
    params.append([f"{c}%" for c in cities])
    return f"and c.municipality_folded like any(${len(params)})"


async def count_matching(
    db, org_id, region: str, nace_prefixes: list[str],
    regions: list[str] | None = None,
    cities: list[str] | None = None,
) -> int:
    """How many untouched companies match at all, ignoring the requested
    count.

    Selection alone cannot tell "here are your five" from "these five are
    everything I have", and the difference matters: a hunt for realitné
    agentúry once returned three property landlords because the pool held
    exactly three companies in the whole sector and the query dutifully
    handed over all of them. Knowing the size of the haystack is what lets
    the answer say so."""
    nace_clause = ""
    params: list = [org_id, region]
    if nace_prefixes:
        params.append([f"{p.rstrip('%')}%" for p in nace_prefixes])
        nace_clause = f"and c.nace_code like any(${len(params)})"
    region_clause = ""
    if regions:
        params.append(regions)
        region_clause = f"and c.region = any(${len(params)})"
    city_clause = _city_clause(cities, params)
    return await db.fetchval(
        f"""select count(*)
            from companies c
            where c.country = $2
              and c.source in ('registeruz_ingest', 'ted_award')
              and c.name !~* 'v likvid|v konkurz'
              {nace_clause}
              {region_clause}
              {city_clause}
              and not exists (select 1 from leads l
                              where l.org_id = $1 and l.company_id = c.id)
              and not exists (select 1 from do_not_contact d
                              where d.org_id = $1 and d.company_id = c.id)""",
        *params,
    )


async def select_candidates(
    db, org_id, region: str, nace_prefixes: list[str], count: int,
    signal_weights: dict | None = None,
    regions: list[str] | None = None,
    required_signals: list[str] | None = None,
    cities: list[str] | None = None,
) -> list[dict]:
    """Next-best untouched companies for this org, ranked on the evidence the
    Lens is about to score. `db` is any asyncpg executor (pool or connection),
    so refill can run inside a transaction.

    signal_weights is the Lens's own weighting; passing it is what turns this
    from "any company with a website" into "the companies most likely to
    qualify for *this* Lens". Omitted, the generic ordering below still
    applies, so an unweighted call degrades to the old behaviour rather than
    failing."""
    nace_clause = ""
    params: list = [org_id, region]
    if nace_prefixes:
        patterns = [f"{p.rstrip('%')}%" for p in nace_prefixes]
        params.append(patterns)
        nace_clause = f"and c.nace_code like any(${len(params)})"
    region_clause = ""
    if regions:
        params.append(regions)
        region_clause = f"and c.region = any(${len(params)})"
    city_clause = _city_clause(cities, params)
    params.append(count)

    # What the *user* asked for outranks what the Lens generally weights: a
    # prompt that says "weak website" should rank a known-weak site above a
    # higher-weighted signal it never mentioned. Requested signals are ordered
    # before the lens's own, and de-duplicated so nothing is ranked twice.
    requested = _ranking_terms(
        {k: 1_000 for k in (required_signals or [])}
    )
    lens_terms = [t for t in _ranking_terms(signal_weights) if t not in requested]
    order_by = ",\n              ".join([
        *requested,
        *lens_terms,
        "(c.website_url is not null) desc",
        "(coalesce((c.raw->>'statement_count')::int, 0) >= 2) desc",
        "(c.website_checked_at is null) desc",
        # Oldest in the pool first. `updated_at desc` was here and is import
        # recency: once 0035 let the backfill walk the pre-2010 backlog, it
        # would have put whichever 1994 shells were imported last night at the
        # front of every queue. Sorting the other way fixes that outright --
        # the backfill adds depth *behind* the existing pool instead of ahead
        # of it -- and needs no signal to do it.
        #
        # datumPoslednejUpravy was the intended fix and cannot be used:
        # sampled across all five id bands, 122 of 122 companies carry the
        # same 2026-07 stamp. It is a register-wide maintenance date, not a
        # record of company activity, so ranking on it is ranking on a
        # constant. It is still persisted -- it costs nothing and may diverge
        # later -- but nothing reads it.
        "c.created_at asc",
    ])

    rows = await db.fetch(
        f"""select c.country, c.ico, c.name
            from companies c
            where c.country = $2
              -- 'ted_award' rows are tender winners: the state just paid them,
              -- which is a stronger qualification than anything in the
              -- registry walk. Both feeds are the pool.
              and c.source in ('registeruz_ingest', 'ted_award')
              and c.name !~* 'v likvid|v konkurz'
              and not (
                c.website_checked_at is not null and c.website_url is null
                and coalesce((c.raw->>'statement_count')::int, 1) < 2
              )
              {nace_clause}
              {region_clause}
              {city_clause}
              and not exists (select 1 from leads l
                              where l.org_id = $1 and l.company_id = c.id)
              and not exists (select 1 from do_not_contact d
                              where d.org_id = $1 and d.company_id = c.id)
            order by
              {order_by}
            limit ${len(params)}""",
        *params,
    )
    return [dict(r) for r in rows]


async def dispatch_targets(
    conn,
    org_id,
    lens,
    targets: list[dict],
    hunt_id=None,
    watch_id=None,
) -> dict:
    """Create leads + paid jobs for targets (dicts with country/ico/name/url).
    Returns the stats /orchestrate reports. Billing contract unchanged: a job
    row exists before its deduction; insufficient credits deletes the job and
    stops dispatching ('no partial charges, no orphan spend')."""
    leads_created = 0
    jobs_enqueued: dict[str, int] = {}
    jobs_skipped: dict[str, str] = {}
    stopped_early = False
    targets_skipped_dnc = 0

    for key in lens["scraper_keys"]:
        if key not in SCRAPERS:
            jobs_skipped[key] = "not implemented yet"
        elif key in DEFERRED_UNTIL_QUALIFIED:
            jobs_skipped[key] = "runs once the lead qualifies"

    for target in targets:
        company_id = await conn.fetchval(
            """insert into companies (country, ico, name, source)
               values ($1, $2, $3, 'orchestrate')
               on conflict (country, ico) do update set updated_at = now()
               returning id""",
            target["country"], target["ico"], target.get("name") or target["ico"],
        )
        # A url can come from the target (user-pasted, persisted for everyone)
        # or from a previous discovery run by any org — companies is the
        # shared registry layer.
        if target.get("url"):
            await conn.execute(
                """update companies
                   set website_url = coalesce(website_url, $2),
                       website_checked_at = coalesce(website_checked_at, now())
                   where id = $1""",
                company_id, target["url"],
            )
            target_url = target["url"]
        else:
            target_url = await conn.fetchval(
                "select website_url from companies where id = $1", company_id
            )

        # The org's do-not-contact registry is absolute.
        dnc = await conn.fetchval(
            """select 1 from do_not_contact
               where org_id = $1 and company_id = $2""",
            org_id, company_id,
        )
        if dnc:
            targets_skipped_dnc += 1
            continue
        lead_id = await conn.fetchval(
            """insert into leads
                 (org_id, company_id, lens_id, hunt_id, watch_id, status)
               values ($1, $2, $3, $4, $5, 'new')
               on conflict (org_id, company_id, lens_id) do update
                 set updated_at = now(),
                     -- Defense in depth: lock_org_dispatch should make this
                     -- conflict unreachable, but if a lead already exists
                     -- without a hunt/watch of its own, let this dispatch
                     -- claim it rather than orphaning hunt_id/watch_id.
                     hunt_id = coalesce(leads.hunt_id, excluded.hunt_id),
                     watch_id = coalesce(leads.watch_id, excluded.watch_id)
               returning id""",
            org_id, company_id, lens["id"], hunt_id, watch_id,
        )
        leads_created += 1

        if stopped_early:
            continue

        discovery_available = (
            "website_discovery" in lens["scraper_keys"]
            and "website_discovery" not in jobs_skipped
        )
        for key in lens["scraper_keys"]:
            if key in jobs_skipped:
                continue
            if key == "website_discovery":
                if target_url:
                    continue
                params = {
                    "country": target["country"],
                    "ico": target["ico"],
                    "name": target.get("name") or target["ico"],
                    "follow_up_scrapers": [
                        k for k in lens["scraper_keys"]
                        if k in URL_SCRAPERS and k in SCRAPERS
                        and k not in DEFERRED_UNTIL_QUALIFIED
                    ],
                }
            elif key in URL_SCRAPERS:
                if not target_url:
                    jobs_skipped.setdefault(
                        key,
                        "runs after website_discovery finds a url"
                        if discovery_available
                        else "target has no url",
                    )
                    continue
                params = {"url": target_url}
            elif key == "financial_growth" and target["country"] != "SK":
                jobs_skipped.setdefault(
                    key, "SK only (CZ has no free structured financials)"
                )
                continue
            else:
                params = {"country": target["country"], "ico": target["ico"]}

            job_id = await conn.fetchval(
                """insert into scrape_jobs
                     (org_id, lead_id, scraper_key, params, credits_deducted)
                   values ($1, $2, $3, $4, false)
                   returning id""",
                org_id, lead_id, key, params,
            )
            try:
                await credits.deduct(
                    org_id, f"scrape.{key}", "scrape_job", job_id
                )
            except credits.InsufficientCredits:
                await conn.execute(
                    "delete from scrape_jobs where id = $1", job_id
                )
                stopped_early = True
                break
            await conn.execute(
                "update scrape_jobs set credits_deducted = true where id = $1",
                job_id,
            )
            jobs_enqueued[key] = jobs_enqueued.get(key, 0) + 1

    if hunt_id is not None and targets:
        await conn.execute(
            """update hunts set tried_count = tried_count + $2, updated_at = now()
               where id = $1""",
            hunt_id, len(targets),
        )

    return {
        "leads_created": leads_created,
        "jobs_enqueued": jobs_enqueued,
        "jobs_skipped": jobs_skipped,
        "stopped_early": stopped_early,
        "targets_skipped_dnc": targets_skipped_dnc,
    }
