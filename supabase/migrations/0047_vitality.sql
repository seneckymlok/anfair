-- Anfair · is this company still doing anything
--
-- The calling queue asks for a phone number and nothing else, so a dormant
-- shell with a website is handed over exactly like a trading business. That is
-- the complaint: too many of the companies coming out have no weight behind
-- them.
--
-- WHAT DOES NOT WORK, measured before building this.
--
-- `statement_count` does not discriminate. 7 909 of the 9 210 callable
-- companies have five or more filed statements; almost everyone files.
--
-- `org_size` is empty for 8 641 of them, so the register's own size band
-- cannot carry it either.
--
-- Revenue would be ideal and is not available. RegisterUZ is the register of
-- financial statements, but the figures sit in report templates whose tables
-- come back empty over this API; only the filing metadata is machine-readable.
-- Chased and abandoned rather than guessed at.
--
-- WHAT DOES WORK. The period of the newest statement. A company whose last
-- filed accounts cover 2016 has stopped; one filing for 2025 is trading. It is
-- the cheapest true liveness signal in the data we can reach.
--
-- Cheap because of one measured shortcut: statement ids sort chronologically,
-- so the three highest ids give the newest period without fetching all of
-- them. Verified on fourteen companies drawn at random from the live pool --
-- fourteen agreed with the full scan, none disagreed. The naive version, the
-- tail of the id array as the register returns it, is wrong: that array is not
-- sorted, and it dated ESET to 2020 when its newest statement is 2025.
alter table public.companies
  add column last_statement_period text,
  add column statements_checked_at timestamptz;

comment on column public.companies.last_statement_period is
  'Period of the newest filed financial statement, as YYYY-MM. The liveness '
  'signal the calling queue ranks on: still filing means still trading. Null '
  'means not looked up yet, which is different from "files nothing" -- that '
  'is a checked row with a null period.';

comment on column public.companies.statements_checked_at is
  'When the filing history was last read. Stamped whether or not a statement '
  'was found, so the pass advances instead of reconsidering the same rows.';

-- The lookup queue, and the queue's own filter. Partial on companies that can
-- actually be rung, since that is the only set this is being gathered for.
create index companies_vitality_idx
  on public.companies (statements_checked_at nulls first, created_at)
  where website_url is not null;

create index companies_last_statement_idx
  on public.companies (last_statement_period desc nulls last);

-- Paced like the other enrichment passes rather than the free ones: each
-- company costs a lookup, a detail and three statement reads against a public
-- service.
insert into scheduled_jobs (key, interval_seconds) values
  ('vitality_check', 1800)
on conflict (key) do nothing;
