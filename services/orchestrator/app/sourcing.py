"""SOURCE gear: registeruz.sk ingest -> the companies pool.

Enumerates accounting units via uctovne-jednotky paging (pokracovat-za-id
cursor, persisted in sourcing_state), pulls each unit's detail, keeps active
s.r.o./a.s. entities (pravnaForma 112/121) with an ICO and name, and upserts
them as companies rows tagged source='registeruz_ingest'. Those rows are what
"propose targets" draws from — Anfair bringing its own targets instead of
waiting for pasted ones.

Two lanes, because they answer different questions and must not block each
other on one cursor:

  BACKFILL walks 0 -> UNIT_CEILING once, with zmenene-od set so early it
  matches every unit, and then goes idle forever. This is the pool's depth.

  RECENT asks what the parameter is actually for: units changed since the last
  successful pass, so new registrations and updates keep arriving. This is the
  pool's freshness.

There used to be a single cursor with an embedded 2024-01-01 window and a
1 750 000 floor beneath it, on the reasoning that older units are dissolved
shells. Measured, that is not true — website rates by band are 18.0% / 14.0% /
12.0% oldest to newest (n=50 each, real website_discovery runs), which at that
sample size means the bands are indistinguishable rather than that old is
better. Either reading leaves the floor unjustified: it was discarding roughly
250 000 companies to buy throughput. The backfill lane buys the same throughput
without the discarding. See migration 0035.

Twelve concurrent detail fetches with connect retries, and one batched
write per page: the round trips to a database on another continent cost
more than every fetch on the page put together. Measured at 372 ids/s in the
dense bands, 221 in the sparse high band.

Run:  ./.venv/bin/python -m app.sourcing [unit_count] [backfill|recent]
"""

import asyncio
import logging
import sys
from datetime import date

import asyncpg
import httpx

from .db import close_pool, get_pool
from .taxonomy import fold

log = logging.getLogger("anfair.sourcing")

CRUZ = "https://www.registeruz.sk/cruz-public/api"

# The backfill lane's finishing line, found by binary search on the paging
# cursor. Ids are handed out chronologically and the register keeps issuing
# them, so this is a floor on the true ceiling, not a constant of nature —
# the recent lane is what covers everything issued after it.
UNIT_CEILING = 2_607_441
# Early enough to match every unit ever registered. The parameter is required;
# this is how you say "no window" in its vocabulary.
BACKFILL_SINCE = "1900-01-01"
# Where the recent lane starts on a database that has never run it. Wide
# enough to heal a long outage, narrow enough not to re-walk the register.
RECENT_COLD_START = "2024-01-01"

BACKFILL_CURSOR = "registeruz_backfill"
RECENT_CURSOR = "registeruz_recent"
# The pre-0035 cursor, left in place and unread. Reverting this file restores
# the old behaviour with its enumeration position intact.
LEGACY_CURSOR = "registeruz_units_2024-01-01"

# Measured against the live API: 4 concurrent detail fetches move ~7 companies
# a second, 16 move ~13. Twelve takes most of that gain while staying a
# reasonable neighbour to somebody's public service. Unchanged by the widening
# — the backfill runs *longer*, never faster.
_CONCURRENCY = 12
_KEEP_FORMS = {"112", "121"}  # s.r.o., a.s. — the shell-company filter
_DEAD_MARKERS = ("v likvidácii", "v konkurze")


def keep(detail: dict) -> bool:
    """Whether this unit belongs in the pool.

    Deliberately says nothing about the unit's id. Age was never part of this
    decision and the band measurements say it should not become part of it:
    what disqualifies a company is being dissolved, being the wrong legal
    form, or having no name to write to — all of which the detail states
    outright."""
    name = detail.get("nazovUJ") or ""
    return bool(
        detail.get("pravnaForma") in _KEEP_FORMS
        and detail.get("ico")
        and name
        and not detail.get("datumZrusenia")
        and not any(m in name.lower() for m in _DEAD_MARKERS)
    )


def _as_date(value) -> date | None:
    """The register writes dates as YYYY-MM-DD, and sometimes not at all.

    An unparseable date is dropped rather than guessed at. `established_on` is
    the one that will eventually matter — it is the only age signal that
    varies, and the band evidence is too thin (n=150) to rank on until the
    backfill has populated it pool-wide."""
    if not value:
        return None
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def to_row(detail: dict) -> tuple:
    """One detail response -> the tuple the upsert below takes.

    Every field here was already in the response and already being thrown
    away; none of it costs a fetch. What stays thrown away is the statutory
    body — those are people's home addresses, and the same rule holds here as
    everywhere else in this codebase."""
    city = detail.get("mesto")
    return (
        detail["ico"],
        detail["nazovUJ"],
        detail.get("skNace"),
        detail.get("kraj"),
        city,
        # Folded here rather than in SQL so the city filter compares two
        # strings produced by one function. The register answers "Bratislava -
        # mestská časť Nové Mesto", the prompt says "bratislava", and only a
        # prefix match over a common folding joins them. See 0036.
        fold(city) if city else None,
        detail.get("ulica"),
        detail.get("psc"),
        detail.get("okres"),
        detail.get("pravnaForma"),
        _as_date(detail.get("datumZalozenia")),
        _as_date(detail.get("datumPoslednejUpravy")),
        detail.get("velkostOrganizacie"),
        # statement_count: how many financial statements this unit has filed —
        # free from the detail we already fetched. Selection ranks 2+ (growth
        # is measurable) above unknowns.
        {"statement_count": len(detail.get("idUctovnychZavierok") or [])},
    )


_UPSERT = """
insert into companies
  (country, ico, name, nace_code, region, municipality, municipality_folded,
   street, postal_code, district, legal_form, established_on,
   register_updated_on, org_size, source, raw)
values ('SK', $1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13,
        'registeruz_ingest', $14)
on conflict (country, ico) do update
  set name                = excluded.name,
      nace_code           = excluded.nace_code,
      region              = excluded.region,
      -- coalesce, not overwrite: a later pass that happens to return a null
      -- city must not erase one an earlier pass established.
      municipality        = coalesce(excluded.municipality, companies.municipality),
      municipality_folded = coalesce(excluded.municipality_folded,
                                     companies.municipality_folded),
      street              = coalesce(excluded.street, companies.street),
      postal_code         = coalesce(excluded.postal_code, companies.postal_code),
      district            = coalesce(excluded.district, companies.district),
      legal_form          = coalesce(excluded.legal_form, companies.legal_form),
      established_on      = coalesce(excluded.established_on, companies.established_on),
      register_updated_on = coalesce(excluded.register_updated_on,
                                     companies.register_updated_on),
      org_size            = coalesce(excluded.org_size, companies.org_size),
      raw                 = companies.raw || excluded.raw,
      updated_at          = now()
"""


async def _write_page(pool, batch: list[tuple], cursor_key: str, last_id: int):
    """One page's companies and the cursor behind them, retried on a dropped
    connection.

    The same argument `_get` makes about HTTP applies to the database, and the
    backfill is what makes it worth acting on: a full sweep is thousands of
    page writes spread over hours against a database on another continent, so
    a connection closed underneath one of them stops being bad luck and starts
    being arithmetic.

    Not written in response to a real blip -- the run that prompted it died
    because the local Docker daemon stopped, which no retry would have
    survived. It is here because the failure mode is cheap to cover and the
    alternative is an unattended job that needs a human per dropped socket.
    Three attempts, then give up: the cursor is committed page by page, so the
    next scheduled tick resumes from the last good page rather than restarting
    the sweep."""
    delay = 1.0
    for attempt in range(1, 4):
        try:
            if batch:
                await pool.executemany(_UPSERT, batch)
            await pool.execute(
                """update sourcing_state
                   set last_id = $2, updated_at = now() where key = $1""",
                cursor_key, last_id,
            )
            return
        except (asyncpg.PostgresConnectionError, ConnectionError, OSError) as exc:
            if attempt == 3:
                raise
            log.warning("page write failed (%s), retry %d", exc, attempt)
            await asyncio.sleep(delay)
            delay *= 2


async def _get(client: httpx.AsyncClient, path: str, attempts: int = 3,
               base_delay: float = 1.0, **params) -> dict:
    """One registry call, retried on transient network failure.

    httpx's transport-level retries cover connection setup only, so a read
    that dies mid-response still raises. A backfill lost its whole run to a
    single ReadError that way; at twelve concurrent requests over tens of
    thousands of calls, one blip is a certainty rather than bad luck.

    `attempts` and `base_delay` are raised for the listing call specifically.
    Details are fetched twelve at a time and a lost one costs a single
    company, so three quick tries is the right trade for them. The listing is
    the pass's only serial step, and losing it ends the pass -- measured over
    a real backfill, 383 of 532 passes made no progress at all because the
    listing failed on the very first call and the process gave up, restarted,
    and failed again. The register sheds listing requests for a while under
    sustained load, so what that needed was patience, not another process."""
    delay = base_delay
    for attempt in range(1, attempts + 1):
        try:
            resp = await client.get(f"{CRUZ}/{path}", params=params)
            resp.raise_for_status()
            return resp.json()
        except (httpx.TransportError, httpx.HTTPStatusError) as exc:
            status = getattr(getattr(exc, "response", None), "status_code", None)
            # A 404 is an answer, not a hiccup: retrying cannot change it.
            if attempt == attempts or (status is not None and status < 500):
                raise
            log.debug("registry %s failed (%s), retry %d", path, exc, attempt)
            await asyncio.sleep(delay)
            delay *= 2
    raise RuntimeError("unreachable")


async def ingest(unit_count: int = 200, lane: str = "recent") -> dict:
    """Walk `unit_count` units of one lane and upsert what belongs in the pool.

    The two lanes differ only in which cursor they carry and which window they
    ask for; the keep/drop and the write are identical, because a company is
    not more or less worth having depending on which pass found it."""
    if lane not in ("backfill", "recent"):
        raise ValueError(f"unknown lane {lane!r}")
    backfill = lane == "backfill"
    cursor_key = BACKFILL_CURSOR if backfill else RECENT_CURSOR

    pool = await get_pool()
    # xmax = 0 distinguishes the row we just created from one that already
    # existed. It matters: a fresh row's updated_at defaults to now(), so
    # without this the recent lane on a new database would ask for units
    # "changed since today" and cold-start into an empty answer.
    row = await pool.fetchrow(
        """insert into sourcing_state (key) values ($1)
           on conflict (key) do update set key = excluded.key
           returning last_id, updated_at, (xmax = 0) as created""",
        cursor_key,
    )
    last_id = row["last_id"]

    if backfill and last_id >= UNIT_CEILING:
        # Done, and staying done. The recent lane covers everything issued
        # after the ceiling, so there is nothing here to resume.
        log.info("backfill complete at cursor %d; nothing to do", last_id)
        # Same keys as every other return from this function. A caller that
        # reads `interrupted` must not get a KeyError purely because the lane
        # happened to be finished.
        return {"units_seen": 0, "companies_kept": 0,
                "cursor": last_id, "lane": lane, "complete": True,
                "interrupted": False}

    if backfill:
        since = BACKFILL_SINCE
    else:
        # Units changed since this lane last ran. A first run has no previous
        # pass to date from, so it cold-starts wide; every run after that asks
        # only for what has moved. The cursor restarts at zero each pass
        # because "changed since yesterday" is a short list to walk from the
        # top, not an enumeration to resume — the row's value only survives to
        # let a pass interrupted mid-list pick up where it stopped.
        prior = row["updated_at"]
        since = (
            RECENT_COLD_START if row["created"] or not prior
            else prior.date().isoformat()
        )
        last_id = 0

    gate = asyncio.Semaphore(_CONCURRENCY)
    transport = httpx.AsyncHTTPTransport(retries=2)
    limits = httpx.Limits(max_connections=_CONCURRENCY)
    seen = kept = 0
    # Whether the pass ended on a failed listing rather than on its own terms.
    # Reported rather than raised, so the scheduler records a short pass
    # instead of a stack trace.
    interrupted = False
    async with httpx.AsyncClient(
        timeout=httpx.Timeout(20.0), transport=transport, limits=limits
    ) as client:
        while seen < unit_count:
            # Exhausting _get's retries here ends the pass; it does not fail
            # it. The page fetch is the one call in this loop with no
            # tolerance built around it -- a detail that dies is skipped by
            # return_exceptions below, but a listing that dies used to take
            # the process down with a traceback.
            #
            # That is the wrong trade for this lane. The backfill is ~26 000
            # page fetches over hours, so a run of three failures is
            # arithmetic rather than misfortune, and the register does stall
            # for a second at a time under load. The cursor is committed page
            # by page, so stopping here costs nothing: the next tick resumes
            # from the last good page. Crashing costs the rest of the sweep.
            try:
                page = await _get(
                    client, "uctovne-jednotky",
                    # Six attempts backing off 2s -> 64s: a minute and a half
                    # of waiting inside the pass, which is cheaper than the
                    # restart it replaces and long enough to outlast the
                    # shedding window that caused 72% of passes to do nothing.
                    attempts=6, base_delay=2.0,
                    **{"zmenene-od": since, "max-zaznamov": 100,
                       "pokracovat-za-id": last_id},
                )
            except (httpx.TransportError, httpx.HTTPStatusError) as exc:
                log.warning(
                    "listing failed at cursor %d (%s); ending pass, "
                    "next run resumes here", last_id, exc,
                )
                interrupted = True
                break
            ids = page.get("id") or []
            if not ids:
                break

            async def _detail(uid):
                async with gate:
                    return await _get(client, "uctovna-jednotka", id=uid)

            details = await asyncio.gather(
                *(_detail(uid) for uid in ids), return_exceptions=True
            )

            # Collected, then written once. One round trip per company to a
            # database on another continent costs more than every fetch on the
            # page put together.
            batch: list[tuple] = []
            for detail in details:
                if isinstance(detail, Exception):
                    continue
                seen += 1
                if keep(detail):
                    batch.append(to_row(detail))

            last_id = ids[-1]
            await _write_page(pool, batch, cursor_key, last_id)
            kept += len(batch)
            if not page.get("existujeDalsieId"):
                break
            if backfill and last_id >= UNIT_CEILING:
                break

    complete = backfill and last_id >= UNIT_CEILING
    return {"units_seen": seen, "companies_kept": kept,
            "cursor": last_id, "lane": lane, "complete": complete,
            "interrupted": interrupted}


if __name__ == "__main__":
    count = int(sys.argv[1]) if len(sys.argv) > 1 else 200
    which = sys.argv[2] if len(sys.argv) > 2 else "recent"

    async def main():
        result = await ingest(count, which)
        print(result)
        await close_pool()

    asyncio.run(main())
