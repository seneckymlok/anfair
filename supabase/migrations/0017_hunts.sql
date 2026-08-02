-- Anfair · goal-driven hunts
-- A hunt used to be a batch: pick N companies, research them, ship whatever
-- survives. Real pools are thin (a live 8-company hunt yielded 0 usable
-- leads), so a hunt becomes a contract: "requested_count qualified leads".
-- The worker refills from the pool every time research settles short of the
-- goal, until fulfilled, the pool runs dry, or the safety cap trips.

create table public.hunts (
  id              uuid primary key default gen_random_uuid(),
  org_id          uuid not null references public.organizations(id) on delete cascade,
  lens_id         uuid not null references public.lenses(id) on delete cascade,
  prompt          text,
  requested_count int  not null check (requested_count between 1 and 25),
  -- {region, nace_prefixes}; null = user pasted explicit targets, no refill.
  criteria        jsonb,
  status          text not null default 'active'
                    check (status in ('active', 'fulfilled', 'exhausted')),
  -- companies dispatched so far; the refill cap is 4x requested_count.
  tried_count     int  not null default 0,
  created_at      timestamptz not null default now(),
  updated_at      timestamptz not null default now()
);
create index hunts_org_status_idx on public.hunts (org_id, status);

alter table public.leads add column hunt_id uuid references public.hunts(id) on delete set null;
create index leads_hunt_idx on public.leads (hunt_id);

alter table public.hunts enable row level security;
create policy hunts_select on public.hunts for select
  using (org_id in (select public.auth_org_ids()));
grant select on public.hunts to authenticated;
