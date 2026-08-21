-- Anfair · the .sk domain file as a website index
--
-- enrichment.py finds a website by guessing. It builds domains out of the
-- legal name, then spends a DNS probe and an HTTP fetch on each guess to
-- learn whether it exists. Measured, that reaches 36% of companies -- and
-- website presence is the whole product signal, so roughly two thirds of the
-- pool sits in an unknown state that costs money to resolve.
--
-- SK-NIC publishes the answer. https://sk-nic.sk/subory/domains.txt is a
-- 47 MB list of every .sk domain in live status, regenerated daily: 486 707
-- domains today, held by 290 116 registrants. With it the guess stops being a
-- guess -- "does eset.sk exist" becomes a primary-key lookup instead of a
-- network round trip.
--
-- Measured against the 14 343 companies whose site was already found the hard
-- way: 93.1% of them appear in this file, and name-slug matching proposes the
-- correct site for 80.7% of them at 90.6% precision, with zero HTTP fetches.
--
-- WHAT IS STORED, AND WHAT IS DELIBERATELY NOT.
--
-- The file carries five columns: domain, registrar id, *registrant id*, NS
-- records, expiry. The registrant id is dropped here and never written --
-- 235 574 of the registrants hold exactly one domain, and a great many of
-- those are natural persons, so an identifier linking a person to a domain is
-- personal data this product has no reason to hold. What stays is a fact
-- about a domain: that it exists, when it expires, and who serves its DNS.
-- That removes the question rather than mitigating it.
--
-- This is a fact table about domains, never about companies. Rows are not
-- companies with a null ICO: that would break the (country, ico) unique key
-- that lead identity and dispatch both rely on, and RLS has no story for a
-- company nobody owns. A domain nothing matches simply stays unmatched, which
-- is an honest state and is what makes the daily diff computable.

create table public.domain_index (
  domain      text primary key,
  -- From `datum exspiracie`, dd.mm.yyyy in the file. 20.3% of the file
  -- expires within 90 days -- a business actively deciding whether to keep
  -- its domain, which is a timing signal the product does not have today.
  expires_on  date,
  -- The registrar's apex, derived from the NS records rather than stored
  -- verbatim: ns.websupport.sk and ns2.websupport.sk are one provider, and
  -- 35.9% of the file sits behind that one. Cheap segmentation, no personal
  -- data.
  ns_provider text,
  -- The diff. `first_seen` is when this domain entered the file and
  -- `last_seen` when it was last present in it: a domain appearing for a
  -- company already in the pool means they just built or rebranded a site.
  -- Both are recorded from this step onward; nothing reads them yet, so the
  -- trigger can be evaluated against real data before it starts making leads.
  first_seen  date not null default current_date,
  last_seen   date not null default current_date
);

comment on table public.domain_index is
  'Every .sk domain in live status, from SK-NIC''s daily domains.txt. A fact '
  'table about domains, never about companies -- matching writes into '
  'companies.website_*, and an unmatched domain stays unmatched. Registrant '
  'and registrar identifiers are deliberately not stored.';

-- The expiry lane's only query: what lapses inside the window. Partial,
-- because a null expiry is not a date anybody waits on.
create index domain_index_expires_idx
  on public.domain_index (expires_on) where expires_on is not null;

-- Provider segmentation, and the refresh's own sanity checks.
create index domain_index_ns_idx on public.domain_index (ns_provider);


-- A match is a candidate, not a fact.
--
-- Name-slug matching is 90.6% precise, which means roughly one proposal in
-- eleven is the wrong company -- a different business that happens to slug
-- the same way. Writing that straight into website_url would corrupt the one
-- column the whole product reads, and it would do so silently, because a
-- wrong domain still fetches and still grades.
--
-- So the proposal lands here and stays here until something proves it.
-- prequalify already fetches each homepage exactly once; confirming the ICO
-- or the company name in that response costs no additional request, and only
-- that confirmation promotes a candidate into website_url with a
-- website_verification of its own. A candidate that never verifies is never
-- a website -- it is a lead this product declined to invent.
alter table public.companies add column website_candidate text;
alter table public.companies add column website_candidate_at timestamptz;

comment on column public.companies.website_candidate is
  'A domain the SK-NIC index proposes for this company by name-slug, not yet '
  'proven to be theirs. Never read as a website: only prequalify''s existing '
  'homepage fetch can promote it into website_url. Matching is 90.6% precise, '
  'so ~1 in 11 of these is a different company that slugs the same way.';

-- The promotion queue: candidates nobody has tried to verify yet. Partial and
-- narrow, because it empties as prequalify works through it.
create index companies_website_candidate_idx
  on public.companies (website_candidate_at)
  where website_candidate is not null and website_url is null;


-- The two jobs the index needs.
--
-- The refresh is daily because the file is regenerated daily; asking more
-- often would download 47 MB to learn nothing. It is also what advances
-- `last_seen`, so the diff is only as sharp as this interval.
--
-- Matching runs more often than the refresh because its input is the *pool*,
-- not the file: the backfill adds companies continuously, and each new batch
-- has never been offered to the index. It costs no HTTP at all -- a slug and
-- an index lookup -- so an hourly pass is cheap and keeps new companies from
-- waiting a day for a candidate.
insert into scheduled_jobs (key, interval_seconds) values
  ('domain_index_refresh', 86400),
  ('domain_match', 3600)
on conflict (key) do nothing;

-- Verification is the gate that makes the 9.4% of wrong proposals harmless,
-- and unlike matching it costs a fetch each, so it runs on its own interval
-- rather than inside the match pass.
insert into scheduled_jobs (key, interval_seconds) values
  ('domain_verify', 1800)
on conflict (key) do nothing;
