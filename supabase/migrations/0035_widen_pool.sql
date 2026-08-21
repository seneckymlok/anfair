-- Anfair · widen the pool, and keep the address we were already fetching
--
-- Two changes that belong together, because the second is what makes the
-- first safe.
--
-- WIDENING. sourcing.py refused to enumerate below unit id 1 750 000, on the
-- reasoning that everything older is "a pool of corpses" -- dissolved, rarely
-- filing, almost never holding a website. Measured against the live API that
-- is not true. Website discovery run over 50 companies drawn from each band:
--
--     unit id 0 -- 1M      18.0% have a site
--     unit id 1M -- 1.75M  14.0%
--     unit id 1.75M +      12.0%
--
-- At n=50 per band those intervals are roughly +/-11 points, so the honest
-- reading is that the bands are *indistinguishable*, not that older companies
-- are richer. Either way the floor has no measured justification: it was
-- discarding ~250k companies to buy throughput, and calling it quality. It
-- becomes a separate backfill lane instead, so throughput stays while the
-- companies stop being thrown away.
--
-- ORDERING. Which is the actual regression risk, and not the one the floor
-- was guarding against. All three pool consumers tiebreak on `updated_at`,
-- which is *import* recency, not company recency -- so a freshly backfilled
-- 1994 company would jump to the front of every queue the night the backfill
-- runs. The existing `statement_count >= 2` tiebreaker does not cover this:
-- 97 593 of 105 471 rows (92.5%) already satisfy it, so it barely
-- discriminates.
--
-- `datumPoslednejUpravy` was meant to be the fix -- the register's own
-- last-touch date, already in every detail response we fetch and discard, on
-- the reasoning that a company the register still touches is worth checking
-- before a dormant one. Measured, it is not that. Sampled across all five id
-- bands, 122 of 122 live companies carry the same 2026-07 stamp: it is a
-- register-wide maintenance date, so ranking on it is ranking on a constant.
--
-- The consumers sort `created_at asc` instead. Oldest in the pool first needs
-- no signal at all and fixes the regression outright -- the backfill queues
-- behind the companies already here rather than ahead of them. The column is
-- still persisted below, because it costs nothing and may diverge later.

alter table public.companies
  add column district            text,
  add column register_updated_on date,
  add column org_size            text,
  add column created_at          timestamptz not null default now();

-- /stats reports "companies touched in the last 24 hours" as the sign that
-- the clock is still ticking. It counted `updated_at`, which the backfill
-- ruins: re-upserting 105k existing rows to fill in their address stamps
-- every one of them, so the figure would read six digits on a backfill night
-- and mean nothing. Counting *new* companies keeps it honest.
--
-- Existing rows get their updated_at as a best-effort origin. For a row the
-- ingest has never re-swept that is exactly its import time; for one it has,
-- it is too recent. There is no better answer available retroactively, and
-- every row written from here on is exact.
update public.companies set created_at = updated_at;

comment on column public.companies.district is
  'okres -- the district between municipality and region, as a LAU code '
  '(SK0422, SK0418), not a name. From the RegisterUZ detail response, which '
  'has carried it all along. Showing it to a person needs a lookup first.';
comment on column public.companies.register_updated_on is
  'datumPoslednejUpravy -- when the register last touched this unit. Recorded '
  'but not read: measured across all five id bands it is one register-wide '
  'maintenance date (122 of 122 sampled companies share it), so it cannot '
  'rank anything. Kept in case it ever starts to vary.';
comment on column public.companies.created_at is
  'When Anfair first wrote this company. Distinct from updated_at, which is '
  'our last import touch and moves for reasons that say nothing about the '
  'company -- a backfill filling in addresses, for one.';
comment on column public.companies.org_size is
  'velkostOrganizacie -- the register''s own size band. Stored unparsed; '
  'nothing ranks on it yet.';

-- The tiebreaker every consumer now orders on, after its own signal terms.
-- Not an index on register_updated_on: that column is a single repeated date,
-- so an index over it would be one enormous equal-keys list and would sort
-- nothing.
create index companies_pool_age_idx on public.companies (created_at);

-- The backfill lane. Deliberately slower than pool_growth rather than faster:
-- a full 0 -> 2 607 441 sweep is ~2.2h of raw fetches and 4-8h end to end, and
-- RegisterUZ is somebody's public service. Chunked at the same 12 concurrent
-- fetches pool_growth already uses -- the rate is unchanged, only the total
-- volume grows -- so this walks the backlog over several nights instead of
-- hammering it in one. It no-ops once the cursor passes the ceiling.
insert into scheduled_jobs (key, interval_seconds) values
  ('pool_backfill', 3600)
on conflict (key) do nothing;
