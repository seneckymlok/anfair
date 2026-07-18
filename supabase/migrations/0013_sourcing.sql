-- Anfair · SOURCE gear: registeruz ingest cursor
-- One row per ingest stream; the worker resumes where it left off. Service-role only:
-- RLS enabled with no policies, so clients can neither read nor move the cursor.

create table public.sourcing_state (
  key        text primary key,
  last_id    bigint not null default 0,
  updated_at timestamptz not null default now()
);
alter table public.sourcing_state enable row level security;

create index companies_source_idx on public.companies (source, country);
