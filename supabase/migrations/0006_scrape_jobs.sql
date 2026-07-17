-- Anfair · the job queue
-- The "lightweight serverless queue" from docs/ARCHITECTURE.md: a plain Postgres table, polled by
-- FastAPI worker processes with `for update skip locked` so multiple workers never grab the same
-- job. No Redis, no Celery, just the database Anfair already has.

create type public.job_status as enum ('queued', 'running', 'succeeded', 'failed');

create table public.scrape_jobs (
  id                uuid primary key default gen_random_uuid(),
  org_id            uuid not null references public.organizations(id) on delete cascade,
  lead_id           uuid not null references public.leads(id) on delete cascade,
  scraper_key       text not null references public.scraper_registry(key),
  status            public.job_status not null default 'queued',
  result            jsonb,
  error             text,
  credits_deducted  boolean not null default false,
  created_at        timestamptz not null default now(),
  started_at        timestamptz,
  finished_at       timestamptz
);

-- The index a worker's poll query actually uses: cheap to find the oldest queued jobs.
create index scrape_jobs_queue_idx on public.scrape_jobs (created_at)
  where status = 'queued';
create index scrape_jobs_lead_idx on public.scrape_jobs (lead_id);
create index scrape_jobs_org_idx on public.scrape_jobs (org_id, status);

alter table public.scrape_jobs enable row level security;

create policy scrape_jobs_all on public.scrape_jobs for all
  using (org_id in (select public.auth_org_ids()))
  with check (org_id in (select public.auth_org_ids()));

grant select, insert, update, delete on public.scrape_jobs to authenticated;

comment on table public.scrape_jobs is
  'Worker poll query: select * from scrape_jobs where status = ''queued'' order by created_at limit N for update skip locked;';
