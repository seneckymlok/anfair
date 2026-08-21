# Anfair — The company pool

Every company Anfair can propose comes from this pool. A hunt never searches the internet for
companies; it searches this table, and what is not in it cannot be sold to anybody. So the pool's
size, its coverage, and its honest limits are product facts, not implementation details.

This document records what is in it, what each source can ever contain, what is deliberately left
out, and every rate that was measured rather than assumed.

## What a usable company is

Not the same as a row. A company with no website is close to worthless to the web-agency persona —
there is nothing to critique, nothing to rebuild, nothing to pitch. The number that matters is
therefore **companies with a verified website**, and it has always been far smaller than the row
count.

Before the widening: 105 471 rows, 14 343 with a verified website — **13.6%**. The pool was large
and hollow.

## Sources

### RegisterUZ (`source = 'registeruz_ingest'`)

The register of financial statements, `registeruz.sk`. Every accounting unit in Slovakia, walked by
unit id.

**Ceiling.** ~355 000 active `s.r.o.` / `a.s.` entities, measured by sampling five id bands
(45.8k / 25.0k / 100.0k / 112.5k / 71.3k). The highest unit id is **2 607 441**, found by binary
search on the paging cursor. Ids are handed out chronologically and the register keeps issuing
them, so that is a floor on the true ceiling rather than a constant — the `recent` lane covers
everything issued after it.

**Two lanes, two cursors.** They answer different questions and must not block each other:

| lane | cursor key | what it does |
|---|---|---|
| backfill | `registeruz_backfill` | walks `0 → 2 607 441` once with `zmenene-od=1900-01-01`, then idles forever |
| recent | `registeruz_recent` | units changed since the lane last ran — new registrations and updates |

**Band yields.** The ingest used to refuse everything below unit id 1 750 000, on the reasoning
that older units are dissolved shells. Measured with real `website_discovery` runs, n=50 per band:

| unit id band | share with a website |
|---|---|
| 0 – 1M | 18.0% |
| 1M – 1.75M | 14.0% |
| 1.75M+ | 12.0% |

At n=50 the intervals are roughly ±11 points, so the honest reading is that the bands are
**indistinguishable** — not that older companies are richer. Either reading leaves the floor
unjustified: it was discarding ~250 000 companies and calling it a quality filter.

**Keep rate varies enormously by band, and this is normal.** Measured across the live sweep,
`s.r.o.`/`a.s.` share of units: 0% around id 200 000 and 800 000, 3.3% at 400 000, **38.3% at
1 200 000**, 25.0% at 1 800 000, 3.3% at 2 300 000. Long stretches of the low bands are sole
traders, so a backfill sitting at zero kept-companies for thousands of ids is working correctly.

**Throughput.** Measured sustained against the live API: **~69 ids/s**, giving roughly 10 hours for
a full sweep. The register sheds *listing* requests under sustained load while continuing to serve
details, so the listing call retries six times backing off 2s → 64s; isolated bursts show none of
this (≈2 000 detail fetches, zero errors), which is why it only appears on a real run.

### TED procurement awards (`source = 'ted_award'`)

Public-contract winners. Small in number but disproportionately useful: a tender winner is both
likelier to have a website and likelier to be hunted, so it leads the queue in `dispatch`,
`enrichment` and `prequalify` alike.

### SK-NIC domain index (`domain_index`)

Not a source of companies — a source of *websites*. See below.

## Finding the websites

This is the pool's real bottleneck. Two mechanisms, and the second exists because the first is weak.

**Guessing (`enrichment.py`).** Builds domains from the legal name, then spends a DNS probe and an
HTTP fetch on each guess. Measured: **~36%** of companies, at ~58 companies a minute.

**The index (`domains.py`).** SK-NIC publishes `https://sk-nic.sk/subory/domains.txt` — every `.sk`
domain in live status, regenerated daily. Loaded in **8.5 seconds**:

| | |
|---|---|
| domains | 486 706 |
| distinct registrants | 290 116 |
| expiring within 90 days | 98 572 (20.3%) |
| largest DNS provider | websupport.sk — 174 889 (35.9%) |

Matching a company to a domain is then a primary-key lookup instead of a network round trip.
Measured against the 14 343 companies whose site was already found the hard way: **93.1%** appear
in the file, and name-slug matching proposes the correct site for **80.7%** at **90.6% precision**,
with zero HTTP fetches.

**The slug is the whole name.** `website_discovery.candidate_domains` also offers the first token
alone, which is right where it lives — it fetches every guess and demands the IČO, so a wrong
`centrum.sk` costs one request and is discarded. The index has no such gate at match time.
Measured over 5 000 pool companies: the first-token stem matched 26.1%, and **19.9% matched on
nothing else** — `centrum.sk` for *Centrum duševného zdravia*, `real.sk` for *REAL Pro SERVICE*.
Restricting to the whole name moved the proposal rate from 67.5% to **39.2%**, and the 28 points
removed were generic words other companies own.

**A match is never a website.** At 90.6% precision roughly one proposal in eleven belongs to a
different company, and a wrong domain still fetches and still grades — it would corrupt the one
column the product reads, silently. Proposals land in `companies.website_candidate` and only
verification promotes them.

**Verification has three outcomes, not two.** Measured on the first real run over 200 candidates:

| outcome | n | what happens |
|---|---|---|
| verified | 96 | promoted to `website_url` with a `website_verification` |
| disproved | 18 | candidate cleared, `website_checked_at` stamped |
| unreachable | 86 | **nothing decided** — candidate kept, queue position moved |

Among the 114 candidates that could actually be read, **96 verified — 84.2%**. The distinction
matters more than it looks: an earlier version treated unreachable as rejection and was therefore
discarding four times more proposals than it was deciding.

Note that verification is *not* free. The plan that introduced the index assumed `prequalify`
already fetches these pages, but `prequalify` selects `where website_url is not null` and a
candidate by definition has none — it would never be fetched at all. One fetch per candidate is
real. What it replaces is several probes per company against domains that mostly do not exist.

## Targeting

**Region** (`companies.region`, NUTS 3). Eight of them, each holding thousands, so narrowing to a
region is always safe. Never asked as a question: the whole country is the right default.

**Town** (`companies.municipality_folded`). The register does **not** answer a city name — it
answers `"Bratislava - mestská časť Nové Mesto"`, `"Košice - mestská časť Sever"`. Equality
matching returns zero rows in production for every prompt naming a city. The filter is therefore a
prefix match over a folded copy, behind a `text_pattern_ops` index, and both the prompt and the
stored value are folded by the same function (`taxonomy.fold`).

A town can legitimately hold too few companies to fill a hunt — region never could. So the
resolution is **narrow, then widen**: counted against the pool under the industry filter the hunt
will actually run, and if the town cannot fill the requested count it is dropped and its region
carries the search. The confirm card states which way it went, because a search that widened
silently is a search that lied.

The town question is asked only when the industry is clustered. Across the 40 NACE divisions
holding 300+ companies, the share sitting in the division's three largest towns runs **10.0% to
76.1%, median 38.6%**. Five clear 60% — film production 76.1%, advertising 66.9%, business support
65.1%, real estate 63.6%, publishing 62.4% — and only those are asked about.

## Deliberately excluded

**Sole traders (živnostníci).** `pravnaForma` 101. They are the majority of low unit-id bands and
are not in the pool at all: the persona sells to companies. Official RPO is CC-BY 4.0 with a REST
API if this is ever revisited.

**The reverse lane.** Scanning pages to find an IČO and match it back to a company was measured and
dropped: Slovak sites do not reliably print one. Homepage only **4.8%**; with fixed contact paths
**13.6%**; following the real contact link **16.8%** at 2.0 fetches per domain — for ~974 000
fetches. 90.7% of reachable pages *are* business sites, so the universe was right; the IČO simply
is not published.

**Registrant identifiers.** The domain file's third column identifies who holds each domain, and
235 574 registrants hold exactly one — many of them natural persons. It is parsed past and never
written. What is stored is a fact about a domain: that it exists, when it expires, who serves its
DNS. This removes the GDPR question rather than mitigating it.

**Bulk WHOIS.** `whois.sk-nic.sk` does expose a registrant's business ID (`eset.sk` returns
`Organization ID: 31333532`, ESET's real IČO), which would be a stronger join than name-slug
matching. It is not used. There is no reverse lookup — querying an IČO returns `INVALID QUERY`, so
an index would require enumerating all ~490 000 domains — and the service's terms forbid exactly
that: *"not to store or reproduce this data in any way without SK-NIC's approval"* and *"not to use
any high-volume, automated, electronic processes"*, with permanent blacklisting as the stated
penalty. The published file gives most of the benefit and asks nobody's permission.

**Third-party RPO SQL dumps.** Terms cover *"testing, students, and charitable/research purposes"*
and so do not cover a commercial product.

**The IČO mod-11 checksum.** Specified as a test in the plan, not implemented: its only consumer
was the reverse lane, which the same plan excluded. Verification compares a company's own known
IČO by exact match, where a checksum adds nothing. Writing it would be dead code.

## Rates worth re-measuring after the backfill lands

Both of these were measured against the pre-widening pool and are not yet re-confirmed at scale:

- the **80.7% / 90.6%** match rates, which need companies with known-good websites as ground truth
- **13.6% → ?** website coverage, the number the whole exercise exists to move

`register_updated_on` is populated but **nothing ranks on it**, and nothing should: sampled across
all five id bands, 122 of 122 live companies carry the same `2026-07` stamp. It is a register-wide
maintenance date, so ordering on it orders on a constant. Consumers sort `created_at asc`.
