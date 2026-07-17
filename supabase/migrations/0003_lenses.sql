-- Anfair · Dynamic Lenses
-- See docs/DYNAMIC_LENSES.md for the full design. lenses.org_id is null for system-provided Lenses
-- (available to every organization) and set for an org's own custom Lens.

create type public.persona as enum
  ('web_agency', 'performance_marketer', 'headhunter', 'b2b_real_estate', 'saas_sales', 'custom');

create table public.scraper_registry (
  key                 text primary key,
  name                text not null,
  description         text not null,
  applicable_personas public.persona[] not null,
  credit_cost         int not null,
  output_schema       jsonb not null,
  created_at          timestamptz not null default now()
);

create table public.lenses (
  id                 uuid primary key default gen_random_uuid(),
  org_id             uuid references public.organizations(id) on delete cascade,
  name               text not null,
  persona            public.persona not null,
  description        text,
  region_default     text,
  scraper_keys       text[] not null,
  signal_weights     jsonb not null default '{}',
  priority_threshold int not null default 70,
  prompt_template    text not null,
  created_at         timestamptz not null default now()
);
create index lenses_org_idx on public.lenses (org_id);
create index lenses_persona_idx on public.lenses (persona);

alter table public.leads add constraint leads_lens_fk
  foreign key (lens_id) references public.lenses(id) on delete set null;

alter table public.scraper_registry enable row level security;
alter table public.lenses           enable row level security;

-- The registry is a shared read-only catalog; system Lenses (org_id null) are readable by anyone
-- signed in, custom Lenses are private to their organization.
create policy scraper_registry_read on public.scraper_registry for select
  using (auth.uid() is not null);
create policy lenses_read on public.lenses for select
  using (org_id is null or org_id in (select public.auth_org_ids()));
create policy lenses_insert on public.lenses for insert
  with check (org_id in (select public.auth_org_ids()));
create policy lenses_update on public.lenses for update
  using (org_id in (select public.auth_org_ids()));
create policy lenses_delete on public.lenses for delete
  using (org_id in (select public.auth_org_ids()));

grant select on public.scraper_registry to authenticated;
grant select, insert, update, delete on public.lenses to authenticated;
