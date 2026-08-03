-- Anfair · the Watch
-- Everything built so far runs because somebody clicked. A hunt is a moment;
-- a watch is a standing instruction that outlives the session, which is the
-- difference between a tool the user remembers to open and a system that
-- produces leads while they sleep.
--
-- The distinction that makes this work: a watch fires on EVENTS, not on the
-- pool. Re-running a hunt would grind through the same companies forever and
-- bill for it. A watch asks a narrower question, "which companies won a
-- contract since I last looked", so it stays quiet on a quiet day and that
-- silence is correct rather than a failure.

create table public.scheduled_jobs (
  key              text primary key,
  interval_seconds int  not null check (interval_seconds >= 60),
  -- Persisted so a restart does not re-run everything: a laptop reopened
  -- twenty times must not pull TED twenty times.
  last_run_at      timestamptz,
  last_status      text check (last_status in ('ok', 'error')),
  last_error       text,
  last_duration_ms int,
  runs             int not null default 0,
  updated_at       timestamptz not null default now()
);

insert into scheduled_jobs (key, interval_seconds) values
  -- TED publishes on working days; daily is as fresh as the source gets.
  ('ted_ingest_sk', 86400),
  -- The registry walk widens the pool a little at a time, forever.
  ('pool_growth', 86400),
  -- Awards land during the day, and a trigger is worth most in its first
  -- hours, so the sweep runs far more often than its inputs change.
  ('watch_sweep', 1800)
on conflict (key) do nothing;

create table public.watches (
  id                 uuid primary key default gen_random_uuid(),
  org_id             uuid not null references public.organizations(id) on delete cascade,
  lens_id            uuid not null references public.lenses(id) on delete cascade,
  -- The sentence the user typed, kept for display: a watch should be
  -- recognisable as the thing they asked for.
  prompt             text not null,
  -- {region, nace_prefixes}, the same shape hunts store.
  criteria           jsonb not null,
  -- A watch spends credits without anyone watching, so it cannot be
  -- unbounded. This is the brake.
  max_leads_per_day  int not null default 5 check (max_leads_per_day between 1 and 25),
  status             text not null default 'active'
                       check (status in ('active', 'paused')),
  last_run_at        timestamptz,
  -- Reporting, and the reason to trust it is working on a quiet week.
  leads_created      int not null default 0,
  created_at         timestamptz not null default now(),
  updated_at         timestamptz not null default now()
);
create index watches_active_idx on public.watches (status, last_run_at);

alter table public.watches enable row level security;
create policy watches_select on public.watches for select
  using (org_id in (select public.auth_org_ids()));
create policy watches_insert on public.watches for insert
  with check (org_id in (select public.auth_org_ids()));
create policy watches_update on public.watches for update
  using (org_id in (select public.auth_org_ids()));
create policy watches_delete on public.watches for delete
  using (org_id in (select public.auth_org_ids()));
grant select, insert, update, delete on public.watches to authenticated;

-- Which watch produced a lead, so the UI can say why it appeared overnight.
alter table public.leads
  add column watch_id uuid references public.watches(id) on delete set null;
create index leads_watch_idx on public.leads (watch_id);
