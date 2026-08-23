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

Run:  ./.venv/bin/python -m app.domains [refresh|match|verify]
"""

import asyncio
import logging
import sys
from datetime import datetime

import httpx

from .db import close_pool, get_pool
from .scrapers.website_discovery import (
    _CONTACT_PATHS,
    _fetch_text,
    _page_matches,
    _registrable_domain,
    _TIMEOUT,
    _UA,
    ico_pattern,
    normalize_name,
)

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

# Never-offered first, oldest in the pool first within that. `website_url is
# null` is the only other condition: a company that already has a site is not
# a question the index is asked to answer.
_CANDIDATES_SQL = """
select id, name from companies
where website_url is null
  and domain_matched_at is null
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
        await _mark_offered(pool, [r["id"] for r in rows])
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
    # Every company considered is stamped, matched or not. Without this a
    # company the index cannot match keeps a null candidate and is selected
    # again by the next pass, forever: measured before the fix, 1 581
    # consecutive passes reconsidered the same 5 000 rows and proposed
    # nothing while 370 000 behind them were never looked at.
    await _mark_offered(pool, [r["id"] for r in rows])
    return {"considered": len(rows), "matched": len(proposals)}


async def _mark_offered(pool, ids: list) -> None:
    """Record that the index was offered to these companies.

    Deliberately not website_checked_at: that means a page was fetched and
    something was learned, and a failed *match* has fetched nothing. Marking
    an unmatched company as checked would say it has no website, which is a
    claim nobody made."""
    await pool.execute(
        "update companies set domain_matched_at = now() where id = any($1)",
        ids,
    )


# How many candidates one verification pass proves or disproves. Unlike
# matching this one does cost HTTP -- one fetch per candidate, plus a contact
# page when the homepage is silent -- so it is sized like the other fetching
# passes in this codebase rather than like the free one above.
VERIFY_BATCH = 200
_VERIFY_CONCURRENCY = 8
# How many times a candidate may be unreachable before it is given up on.
# Keeping it forever is what "try again later" means without a counter, and
# 43% of candidates are unreachable on any given pass -- so the queue would
# never empty and the dead hosts would be re-fetched on every lap. Three
# attempts across separate passes is enough that an afternoon of downtime does
# not write a real site off.
MAX_VERIFY_ATTEMPTS = 3
# A batch where *every* fetch failed may be this machine's problem rather than
# two hundred companies going offline in the same second. May be -- and the
# first version of this rule assumed it, which was wrong in the one state that
# matters. Mid-queue an all-unreachable batch really is a local blip (measured:
# 8 of 199 batches came back 195-200 unreachable while the normal range is
# 0-120). But the queue drains good candidates first, so at the tail *every*
# remaining candidate is a dead domain and an all-unreachable batch is simply
# the truth. Assuming a blip there refunded the attempt every time and the
# pass looped on the same 199 rows forever -- the exact infinite queue
# MAX_VERIFY_ATTEMPTS exists to prevent, reintroduced by the rule meant to
# refine it.
#
# So it is checked instead of assumed. Two hosts that are reliably up are
# fetched; a blip is only declared when those fail too. Two, not one, because
# a single control conflates "our network is down" with "that one site is
# down" -- tatrabanka.sk was unreachable during this very diagnosis while the
# network was fine.
_BLIP_FLOOR = 20
_BLIP_CONTROLS = ("https://sk-nic.sk", "https://eset.sk")

_VERIFY_SQL = """
select id, ico, name, website_candidate, website_candidate_attempts
from companies
where website_candidate is not null
  and website_url is null
  and website_candidate_attempts < $2
order by website_candidate_at asc
limit $1
"""


async def verify_candidates(limit: int = VERIFY_BATCH) -> dict:
    """Prove a proposed domain belongs to the company, or drop it.

    The gate the whole design depends on. Matching is 90.6% precise; this is
    what makes the remaining 9.4% harmless instead of silently wrong. Proof is
    website_discovery's own rule, imported rather than restated: the company's
    ICO on the page (Slovak law puts it in the imprint), or failing that its
    name on a page that is not parked -- and the .sk TLD condition the weak
    rule requires is satisfied by construction, since every domain in this
    index is .sk.

    A candidate that does not verify is cleared, not kept and not promoted.
    `website_checked_at` is stamped either way so the pass moves on instead of
    re-fetching the same page every hour.

    ON COST. The plan this implements said confirming a candidate is free
    because "prequalify already fetches the homepage once". That is not so:
    prequalify selects `where website_url is not null`, and a candidate by
    definition has none -- it would never be fetched at all. The fetch here is
    real. What it replaces is enrichment guessing: several probes per company
    against domains that mostly do not exist, versus one fetch against a
    domain the register says does. That is a large saving, just not a free
    one, and the difference is worth stating rather than inheriting."""
    pool = await get_pool()
    rows = await pool.fetch(_VERIFY_SQL, limit, MAX_VERIFY_ATTEMPTS)
    if not rows:
        return {"checked": 0, "verified": 0, "rejected": 0}

    gate = asyncio.Semaphore(_VERIFY_CONCURRENCY)
    outcomes: list[tuple] = []

    async with httpx.AsyncClient(
        timeout=_TIMEOUT, follow_redirects=True, headers={"User-Agent": _UA}
    ) as client:

        async def one(row):
            try:
                await _one(row)
            except Exception:
                # Every row taken from the queue must produce an outcome. An
                # exception used to drop the row from `outcomes` entirely: it
                # was never settled, never deferred, and its attempt was never
                # spent, so it returned to the queue forever -- and because
                # `checked` counted outcomes rather than rows, a batch where
                # everything raised was indistinguishable from an empty queue.
                # That is how the supervisor reported COMPLETE with work left.
                log.warning("verification raised for %s", row["ico"],
                            exc_info=True)
                outcomes.append((
                    row["id"], None, None, True,
                    row["website_candidate_attempts"] + 1
                    >= MAX_VERIFY_ATTEMPTS,
                ))

        async def _one(row):
            domain = row["website_candidate"]
            ico_re = ico_pattern(row["ico"])
            name_base = normalize_name(row["name"])
            async with gate:
                fetched = await _fetch_text(client, f"https://{domain}")
                verdict = None
                origin = None
                if fetched:
                    origin, text = fetched
                    verdict = _page_matches(text, ico_re, name_base)
                    # The imprint is as often on the contact page as the
                    # homepage. Only tried when the homepage was silent, and
                    # only until something matches.
                    for path in _CONTACT_PATHS if verdict is None else ():
                        page = await _fetch_text(client, f"{origin}{path}")
                        if page and (verdict := _page_matches(
                            page[1], ico_re, name_base
                        )):
                            break
            # Three outcomes, not two. A page that was read and did not
            # prove ownership is a real negative and the candidate goes. A
            # page that could not be read at all proves nothing either way --
            # discarding on that would let one bad minute delete a correct
            # proposal permanently -- so the candidate stays and only its
            # timestamp moves, which sends it to the back of this queue.
            spent = (
                fetched is None
                and row["website_candidate_attempts"] + 1 >= MAX_VERIFY_ATTEMPTS
            )
            outcomes.append((row["id"], origin if verdict else None, verdict,
                             fetched is None, spent))

        await asyncio.gather(*(one(r) for r in rows), return_exceptions=True)

    # Nothing in the batch could be read at all: that is this machine, not
    # every one of these companies at once. Requeue without charging an
    # attempt, and report it so a run of these is visible rather than looking
    # like the register is full of dead sites.
    blip = False
    if (
        len(outcomes) >= _BLIP_FLOOR
        and all(unread for *_, unread, _spent in outcomes)
    ):
        async with httpx.AsyncClient(
            timeout=_TIMEOUT, follow_redirects=True, headers={"User-Agent": _UA}
        ) as probe:
            reached = await asyncio.gather(
                *(_fetch_text(probe, url) for url in _BLIP_CONTROLS),
                return_exceptions=True,
            )
        # Every control unreachable too: it is us. Any control answering means
        # the network is fine and these candidates are simply dead.
        blip = all(isinstance(r, Exception) or r is None for r in reached)
    if blip:
        await pool.executemany(
            "update companies set website_candidate_at = now() where id = $1",
            [(i,) for i, *_ in outcomes],
        )
        return {"checked": len(rows), "verified": 0, "disproved": 0,
                "unreachable": len(outcomes), "given_up": 0, "blip": True}

    # An unreachable candidate on its last allowed attempt is settled rather
    # than deferred: three passes found nothing to read, which is the same
    # "no verifiable website" website_discovery has always reported. Deferring
    # it again would be the infinite queue this counter exists to prevent.
    settled = [
        (i, o, v) for i, o, v, unread, spent in outcomes
        if not unread or spent
    ]
    deferred = [
        (i,) for i, _, _, unread, spent in outcomes if unread and not spent
    ]

    # Verified promotes the candidate into the column the product reads;
    # a read-and-disproved candidate is cleared. Neither leaves a proposal
    # lying around looking like a fact.
    if settled:
        await pool.executemany(
            """update companies
                  set website_url          = $2,
                      website_verification = $3,
                      website_checked_at   = now(),
                      website_candidate    = null,
                      website_candidate_at = null
                where id = $1""",
            settled,
        )
    # Unreachable: nothing is claimed and nothing is thrown away. Only the
    # queue position moves, so the next pass starts with candidates nobody
    # has failed to reach yet.
    if deferred:
        await pool.executemany(
            """update companies
                  set website_candidate_at = now(),
                      website_candidate_attempts
                        = website_candidate_attempts + 1
                where id = $1""",
            deferred,
        )

    verified = sum(1 for _, _, v in settled if v)
    given_up = sum(1 for *_, unread, spent in outcomes if unread and spent)
    # len(rows), not len(outcomes): what was taken from the queue. The caller
    # stops when this is zero, so it has to mean "the queue is empty" and
    # nothing else.
    return {"checked": len(rows), "verified": verified,
            "disproved": len(settled) - verified - given_up,
            "unreachable": len(deferred), "given_up": given_up}


if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else "refresh"

    async def main():
        if which == "match":
            print(await match_pool())
        elif which == "verify":
            print(await verify_candidates())
        else:
            print(await refresh_index())
        await close_pool()

    asyncio.run(main())
