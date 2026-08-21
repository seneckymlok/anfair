"""Pool pre-qualification: find out which sites are weak before anybody asks.

Selection used to be blind to the one thing it most needed to know. A hunt for
"companies with a failing website" picked candidates ordered by whether a site
existed at all, spent fifteen credits researching each, and only then learned
whether the site was actually failing. Measured yield: 3.6% of researched leads
cleared their lens. That is not a scoring problem, it is a sampling problem --
the pool held the answer for nobody, so every hunt paid to rediscover it.

This fills it in, and the shape of the job is inherited from enrichment.py
(website discovery) for the same three reasons.

One fetch, both signals. ad_pixel_detect and tech_failure_grade each fetch the
homepage separately during research. Here a single response feeds both
extractors -- their own parsers, imported rather than reimplemented -- so the
cost of grading a company is one HTTP request.

No language model, no PageSpeed. Mobile Lighthouse is the strongest clause
tech_failure has and it is unusable at pool scale: a run takes 30-60 seconds
and burns a quota the letters people are waiting for also need. HTTPS state and
a stale footer year are free from the HTML already in hand, and they are the
two clauses that need no third party at all.

Priority, not breadth. Same ordering as selection itself: tender winners first,
then companies with filed statements. The pool warms up in the order hunts will
ask for it.

Nothing here is billed. It writes the shared companies table, not any
organization's ledger.

A prior, never a verdict. `tech_weak` true means cheap evidence was found;
false means none was, which is not the same as a healthy site (Lighthouse was
never run). `ads_uncertain` marks a site whose tags live in a tag manager a
static fetch cannot read. The per-lead scrapers still decide every score, so a
ranking mistake costs a candidate slot, never a wrong lead.

Run:  ./.venv/bin/python -m app.prequalify [batch]
"""

import asyncio
import logging
import sys
from datetime import date

import httpx

import re

from .db import close_pool, get_pool
from .scrapers.ad_pixel import _GTM_CONTAINER, _scan
from .scrapers.tech_failure import _footer_year, _tech_stack

log = logging.getLogger("anfair.prequalify")

_CONCURRENCY = 8
_TIMEOUT = httpx.Timeout(15.0)
_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0 Safari/537.36"
)
# Matches scoring.COPYRIGHT_STALE_YEARS. Kept in step deliberately: a prior
# that used a different definition of "stale" than the scorer would rank
# companies the scorer then refuses.
COPYRIGHT_STALE_YEARS = 2
# How long a reading stays good. Sites are rebuilt, and a company graded a year
# ago may no longer be a prospect -- but re-reading too eagerly spends the
# pass on companies already known instead of the ones never seen.
REREAD_AFTER_DAYS = 90

# Consent managers hide tags behind a click. ad_pixel_detect documents this as
# its known limitation (verified on dedoles.sk, whose pixels a static fetch
# cannot see), and it matters more here than there: the Real Estate lens scores
# the *absence* of ads at 40, so ranking a consent-gated site as "confidently
# no ads" would push exactly the wrong candidates to the front of a hunt. A
# recognised CMP therefore makes the reading uncertain rather than negative.
_CMP_MARKERS = re.compile(
    r"cookiebot|onetrust|cookieyes|iubenda|klaro|termly|usercentrics"
    r"|cookieconsent|cookie-consent|didomi|quantcast|sourcepoint",
    re.I,
)

# Same priority order as dispatch.select_candidates and enrichment: grade the
# companies most likely to be hunted first.
_CANDIDATES_SQL = """
select c.id, c.website_url
from companies c
where c.website_url is not null
  and (c.site_signals_at is null
       or c.site_signals_at < now() - make_interval(days => $2::int))
order by
  (select max(a.publication_date) from procurement_awards a
     where a.country = c.country and a.winner_ico = c.ico
       and a.publication_date >= current_date - 180) desc nulls last,
  (coalesce((c.raw->>'statement_count')::int, 0) >= 2) desc,
  -- `site_signals_at nulls first` is this pass's own queue discipline --
  -- never graded outranks graded-but-stale -- so it keeps its place. Unlike
  -- dispatch and enrichment there was no `updated_at` here to replace; pool
  -- age is *added* below it, to break the ties it leaves, which the 0035
  -- backfill made numerous.
  c.site_signals_at nulls first,
  c.created_at asc
limit $1
"""


async def _fetch(client: httpx.AsyncClient, url: str):
    """Homepage over https, falling back to http. Returns (html, headers,
    https_enabled) or None when the site cannot be read at all."""
    host = url.split("//", 1)[-1].split("/", 1)[0]
    if not host:
        return None
    for scheme in ("https", "http"):
        try:
            resp = await client.get(f"{scheme}://{host}")
            resp.raise_for_status()
            # An http request that redirected to https is still an https site.
            return resp.text, resp.headers, resp.url.scheme == "https"
        except httpx.HTTPError:
            continue
    return None


def _grade(html: str, headers: httpx.Headers, https_enabled: bool) -> dict:
    found = _scan(html)
    platforms: list[str] = []
    if found["google_id"]:
        platforms.append("google_ads")
    if found["meta_init_id"] or found["meta_loader"]:
        platforms.append("meta")

    footer_year = _footer_year(html)
    stale_footer = (
        footer_year is not None
        and date.today().year - int(footer_year) > COPYRIGHT_STALE_YEARS
    )
    return {
        "https": https_enabled,
        "footer_year": footer_year,
        "stack": _tech_stack(html, headers),
        "has_ads": bool(platforms),
        "ad_platforms": platforms,
        # Nothing inline, but something is standing in the way of seeing it: a
        # tag manager whose contents this fetch cannot read, or a consent gate
        # that injects tags only after a click. Recorded so a lens looking for
        # the *absence* of ads never ranks on a guess.
        "ads_uncertain": not platforms
        and bool(_GTM_CONTAINER.search(html) or _CMP_MARKERS.search(html)),
        # The two tech_failure clauses readable without PageSpeed.
        "tech_weak": (not https_enabled) or stale_footer,
    }


async def prequalify(limit: int = 200) -> dict:
    """Grade the next `limit` companies that have a site and no fresh reading."""
    pool = await get_pool()
    rows = await pool.fetch(_CANDIDATES_SQL, limit, REREAD_AFTER_DAYS)
    if not rows:
        return {"graded": 0, "unreachable": 0, "tech_weak": 0, "with_ads": 0}

    gate = asyncio.Semaphore(_CONCURRENCY)
    graded: list[tuple] = []
    unreachable = 0

    async with httpx.AsyncClient(
        timeout=_TIMEOUT, follow_redirects=True, headers={"User-Agent": _UA}
    ) as client:

        async def one(row):
            nonlocal unreachable
            async with gate:
                try:
                    fetched = await _fetch(client, row["website_url"])
                except Exception:
                    fetched = None
            if fetched is None:
                # Unreachable is a reading too: stamped so the pass moves on
                # rather than retrying the same dead host every half hour.
                unreachable += 1
                graded.append((row["id"], {"unreachable": True}))
                return
            graded.append((row["id"], _grade(*fetched)))

        await asyncio.gather(*(one(r) for r in rows), return_exceptions=True)

    if graded:
        await pool.executemany(
            """update companies
               set site_signals = $2, site_signals_at = now()
               where id = $1""",
            graded,
        )

    return {
        "graded": len(graded),
        "unreachable": unreachable,
        "tech_weak": sum(1 for _, g in graded if g.get("tech_weak")),
        "with_ads": sum(1 for _, g in graded if g.get("has_ads")),
    }


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    count = int(sys.argv[1]) if len(sys.argv) > 1 else 200

    async def main():
        try:
            print(await prequalify(count))
        finally:
            await close_pool()

    asyncio.run(main())
