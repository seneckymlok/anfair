-- Anfair · universal companies + leads
-- companies is the shared public-registry layer (same shape across every persona/Lens); leads is
-- the per-organization work layer. Generalized from STP OS's registry_companies/leads: no
-- website-specific columns here, those signals live in lens-specific tables (see 0006).

create table public.companies (
  id             uuid primary key default gen_random_uuid(),
  country        text not null check (country in ('SK', 'CZ')),
  ico            text not null,
  name           text not null,
  legal_form     text,
  nace_code      text,
  nace_text      text,
  street         text,
  municipality   text,
  region         text,
  postal_code    text,
  established_on date,
  terminated_on  date,
  source         text not null,
  raw            jsonb not null default '{}',
  updated_at     timestamptz not null default now(),
  unique (country, ico)
);
create index companies_nace_idx on public.companies (country, nace_code);
create index companies_region_idx on public.companies (country, region);

create type public.lead_status as enum
  ('new', 'queued', 'contacted', 'replied', 'interested', 'won', 'lost', 'do_not_contact', 'needs_manual_review');

create table public.leads (
  id             uuid primary key default gen_random_uuid(),
  org_id         uuid not null references public.organizations(id) on delete cascade,
  company_id     uuid not null references public.companies(id) on delete cascade,
  lens_id        uuid,                      -- set after 0003 creates lenses; fk added there
  status         public.lead_status not null default 'new',
  priority_score int not null default 0,
  priority_flag  text,                       -- e.g. 'HIGH_PRIORITY_WASTE', lens-defined, not an enum
  notes          text,
  created_at     timestamptz not null default now(),
  updated_at     timestamptz not null default now(),
  unique (org_id, company_id, lens_id)
);
create index leads_org_status_idx on public.leads (org_id, status, priority_score desc);

create table public.do_not_contact (
  id          uuid primary key default gen_random_uuid(),
  org_id      uuid not null references public.organizations(id) on delete cascade,
  company_id  uuid references public.companies(id) on delete cascade,
  email       text,
  reason      text,
  created_at  timestamptz not null default now(),
  check (company_id is not null or email is not null)
);
create index do_not_contact_org_idx on public.do_not_contact (org_id, company_id);

alter table public.companies       enable row level security;
alter table public.leads           enable row level security;
alter table public.do_not_contact  enable row level security;

create policy companies_read on public.companies for select
  using (auth.uid() is not null);

create policy leads_all on public.leads for all
  using (org_id in (select public.auth_org_ids()))
  with check (org_id in (select public.auth_org_ids()));
create policy dnc_all on public.do_not_contact for all
  using (org_id in (select public.auth_org_ids()))
  with check (org_id in (select public.auth_org_ids()));

grant select on public.companies to authenticated;
grant select, insert, update, delete on public.leads, public.do_not_contact to authenticated;
