-- Anfair · The Loop, phase 1: the pipeline (PITCH gear)
-- lead_events is the org's append-only sales memory: every status transition, who made it,
-- and why. Analytics reads this, never the mutable leads row. leads.signals persists which
-- lens signals passed at scoring time, so outcome analytics can join "what we knew" to
-- "what happened" without recomputing history.

create table public.lead_events (
  id            uuid primary key default gen_random_uuid(),
  lead_id       uuid not null references public.leads(id) on delete cascade,
  org_id        uuid not null references public.organizations(id) on delete cascade,
  actor_user_id uuid references auth.users(id),
  from_status   public.lead_status,
  to_status     public.lead_status not null,
  note          text,
  created_at    timestamptz not null default now()
);
create index lead_events_lead_idx on public.lead_events (lead_id, created_at desc);
create index lead_events_org_idx on public.lead_events (org_id, created_at desc);

alter table public.lead_events enable row level security;
create policy lead_events_read on public.lead_events for select
  using (org_id in (select public.auth_org_ids()));
-- Append-only by design: members insert, nobody updates or deletes history.
create policy lead_events_insert on public.lead_events for insert
  with check (org_id in (select public.auth_org_ids()));
grant select, insert on public.lead_events to authenticated;

alter table public.leads
  add column signals jsonb not null default '{}';
