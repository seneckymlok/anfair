"""SK-NIC domain file -> the website index.

enrichment.py finds a website by guessing: it builds domains out of the legal
name and spends a DNS probe and an HTTP fetch on each guess to learn whether
one exists. Measured, that reaches 36% of companies -- and website presence is
the product's whole signal, so two thirds of the pool sits in an unknown state
that costs a round trip to resolve.

SK-NIC publishes the answer outright. domains.txt is every .sk domain in live
status, regenerated daily: 486 707 domains today. With it, "does eset.sk
exist" stops being a network question and becomes a primary-key lookup.

Measured against the 14 343 companies whose site was already found the hard
way: 93.1% appear in the file, and name-slug matching proposes the correct
site for 80.7% of them at 90.6% precision, with zero HTTP fetches.

Two things this module deliberately does not do:

It does not store who holds a domain. The file's third column is a registrant
identifier and 235 574 registrants hold exactly one domain -- a great many of
them natural persons. An identifier tying a person to a domain is personal
data with no use here, so it is parsed past and never written. What is kept is
a fact about a domain: that it exists, when it expires, who serves its DNS.

It does not decide that a company owns a domain. Matching is 90.6% precise,
so roughly one proposal in eleven is a different business that slugs the same
way, and a wrong domain still fetches and still grades -- it would corrupt the
one column the product reads, silently. A match is written to
`website_candidate` and stays there until prequalify's existing homepage fetch
proves it. See migration 0037.

Run:  ./.venv/bin/python -m app.domains [refresh|match]
"""

import asyncio
import logging
import sys
from datetime import datetime

import httpx

from .db import close_pool, get_pool
from .scrapers.website_discovery import _registrable_domain, normalize_name

log = logging.getLogger("anfair.domains")

# The published file. 47 MB, plain text, regenerated daily.
DOMAINS_URL = "https://sk-nic.sk/subory/domains.txt"

# sk-nic.sk answers 403 to httpx's default User-Agent and 200 to anything that
# names itself, so one is required. This one is honest on purpose: the browser
# string website_discovery sends is there because sites cloak content from
# non-browsers, which is not what is happening here -- this is a published
# file being served to a program, and saying which program is the courteous
# and the truthful answer. If SK-NIC ever wants to rate-limit or block us,
# this is what lets them.
_UA = "anfair/1.0 (+https://anfair.sk)"

# Six `--` comment lines, then this column header, then the rows. Matched by
# content rather than by line number: a file whose preamble grows by a line
# must not silently shift every field by one.
_COLUMNS = "domena;ID reg;ID drzitela;NS;datum exspiracie"

# Below this the file is not one we recognise. The real one holds ~487k rows;
# anything under a hundred thousand means a truncated download or an error
# page served with a 200, and overwriting a good index with that is worse than
# skipping a day.
_MIN_PLAUSIBLE_ROWS = 100_000


def ns_provider(ns_field: str) -> str | None:
    """The DNS provider's apex from a domain's NS records.

    `ns.websupport.sk,ns2.websupport.sk` is one provider, not two, and 35.9%
    of the file sits behind that single one -- so the apex is the useful unit
    and the individual hostnames are noise. Reuses website_discovery's own
    registrable-domain reduction rather than a second copy of the same rule."""
    first = (ns_field or "").split(",")[0].strip().lower()
    if not first or "." not in first:
        return None
    return _registrable_domain(first)


def _parse_expiry(value: str):
    """`datum exspiracie` is dd.mm.yyyy. Unparseable means absent.

    Never guessed at: the expiry drives a timing signal, and a wrong date
    would put a company in the ninety-day window on a day nobody chose."""
    try:
        return datetime.strptime(value.strip(), "%d.%m.%Y").date()
    except (ValueError, AttributeError):
        return None


def parse(text: str) -> list[tuple]:
    """File body -> (domain, expires_on, ns_provider) rows.

    The registrant and registrar columns are read and dropped here, which is
    the only place in this process where they exist at all."""
    rows: list[tuple] = []
    seen_header = False
    for line in text.splitlines():
        if not line or line.startswith("--"):
            continue
        if not seen_header:
            if line.strip() == _COLUMNS:
                seen_header = True
            continue
        parts = line.split(";")
        if len(parts) != 5:
            continue
        domain = parts[0].strip().lower()
        if not domain.endswith(".sk"):
            continue
        rows.append((domain, _parse_expiry(parts[4]), ns_provider(parts[3])))
    if not seen_header:
        raise ValueError("domains.txt: column header not found")
    return rows


async def refresh_index() -> dict:
    """Download today's file and fold it into domain_index.

    Upsert, never replace. A domain that drops out of the file keeps its row
    with `last_seen` frozen at the day it was last present -- which is what
    makes "this domain went away" answerable at all. Truncating and reloading
    would answer it with silence."""
    async with httpx.AsyncClient(
        timeout=httpx.Timeout(120.0), headers={"user-agent": _UA}
    ) as client:
        resp = await client.get(DOMAINS_URL)
        resp.raise_for_status()
        rows = parse(resp.text)

    if len(rows) < _MIN_PLAUSIBLE_ROWS:
        raise ValueError(
            f"domains.txt held {len(rows)} rows, expected >= "
            f"{_MIN_PLAUSIBLE_ROWS}; refusing to overwrite the index"
        )

    pool = await get_pool()
    async with pool.acquire() as conn:
        async with conn.transaction():
            await conn.execute(
                """create temp table domain_load
                     (domain text, expires_on date, ns_provider text)
                   on commit drop"""
            )
            await conn.copy_records_to_table("domain_load", records=rows)
            # first_seen defaults to today for a domain never seen before; for
            # one already present it is left alone and only last_seen moves.
            await conn.execute(
                """insert into domain_index
                     (domain, expires_on, ns_provider, first_seen, last_seen)
                   select domain, expires_on, ns_provider,
                          current_date, current_date
                     from domain_load
                   on conflict (domain) do update
                     set expires_on  = excluded.expires_on,
                         ns_provider = excluded.ns_provider,
                         last_seen   = current_date"""
            )
            total = await conn.fetchval("select count(*) from domain_index")
            fresh = await conn.fetchval(
                "select count(*) from domain_index "
                "where first_seen = current_date"
            )
    log.info("domain index refreshed: %d in file, %d total", len(rows), total)
    return {"in_file": len(rows), "total": total, "first_seen_today": fresh}


# How many companies one matching pass proposes for. Matching costs no HTTP at
# all -- a slug and an index lookup -- so the only reason to bound it is to
# keep one scheduler tick short.
MATCH_BATCH = 5_000

_CANDIDATES_SQL = """
select id, name from companies
where website_url is null
  and website_candidate is null
  and website_checked_at is null
  and name !~* 'v likvid|v konkurz'
order by created_at asc
limit $1
"""


def slugs(name: str) -> list[str]:
    """The `.sk` domains a company's *whole* name could be, likeliest first.

    Built on website_discovery.normalize_name -- the same fold-and-strip that
    turns "PEKO HOLDING Ružomberok,spol. s r.o." into "peko holding
    ruzomberok" -- but deliberately NOT on its candidate_domains, which also
    offers the first token alone.

    That stem is right where it lives and wrong here. enrichment fetches every
    guess and demands the ICO on the page, so a wrong `centrum.sk` costs one
    request and is thrown away. This index has no such gate at match time, and
    measured over 5 000 pool companies the first-token stem matched 26.1% of
    them while 19.9% matched on *nothing else* -- one company in five would
    have been handed a generic word somebody else owns: centrum.sk for
    "Centrum duševného zdravia", real.sk for "REAL Pro SERVICE". Those are not
    proposals, they are noise with a plausible shape, and every one of them
    would spend a prequalify fetch to disprove.

    Only `.sk`: the file is the .sk registry, so a .com guess is not a
    question this index can answer."""
    tokens = normalize_name(name).split()
    if not tokens:
        return []
    out: list[str] = []
    for stem in ("".join(tokens), "-".join(tokens) if len(tokens) > 1 else ""):
        if 3 <= len(stem) <= 40 and stem not in out:
            out.append(stem)
    return [f"{stem}.sk" for stem in out]


async def match_pool(limit: int = MATCH_BATCH) -> dict:
    """Propose a domain for companies that have no website yet.

    Each company's whole-name slugs are looked up in the index instead of
    being fetched. First hit wins, and it is written as a candidate, not as a
    website. Nothing here promotes anything."""
    pool = await get_pool()
    rows = await pool.fetch(_CANDIDATES_SQL, limit)
    if not rows:
        return {"considered": 0, "matched": 0}

    # One round trip for the whole batch: the guesses are built in Python and
    # intersected against the index in a single query, rather than a lookup
    # per candidate per company.
    guesses: dict[str, list[str]] = {}
    every: set[str] = set()
    for row in rows:
        sk = slugs(row["name"])
        if sk:
            guesses[row["id"]] = sk
            every.update(sk)
    if not every:
        return {"considered": len(rows), "matched": 0}

    live = {
        r["domain"] for r in await pool.fetch(
            "select domain from domain_index where domain = any($1)",
            list(every),
        )
    }

    proposals = []
    for company_id, sk in guesses.items():
        hit = next((d for d in sk if d in live), None)
        if hit:
            proposals.append((company_id, hit))

    if proposals:
        await pool.executemany(
            """update companies
                  set website_candidate = $2, website_candidate_at = now()
                where id = $1""",
            proposals,
        )
    return {"considered": len(rows), "matched": len(proposals)}


if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else "refresh"

    async def main():
        print(await (match_pool() if which == "match" else refresh_index()))
        await close_pool()

    asyncio.run(main())
