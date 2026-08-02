-- Anfair · drafting becomes a queued job
-- POST /leads/{id}/draft used to run the whole chain inside the request: two
-- model calls, one of them on the slow drafting model. That was tolerable
-- only while calls were unpaced. Now that the LLM port paces requests per
-- model to stay inside free-tier quotas, ten drafts in a row queue behind
-- each other, and the tenth would hold an HTTP request open for over a
-- minute before the browser gave up on it.
--
-- Drafting therefore joins scraping in the worker: the request enqueues and
-- returns, the worker produces the letter, and the UI shows it arriving. The
-- rate limit stops being an error the user sees and becomes a queue they
-- watch drain, which is the same treatment research already gets.

create table public.draft_jobs (
  id               uuid primary key default gen_random_uuid(),
  org_id           uuid not null references public.organizations(id) on delete cascade,
  lead_id          uuid not null references public.leads(id) on delete cascade,
  status           text not null default 'queued'
                     check (status in ('queued', 'running', 'succeeded', 'failed')),
  -- The drafts row this job produced, once it has one.
  draft_id         uuid references public.drafts(id) on delete set null,
  error            text,
  -- Charged at enqueue so an out-of-credits user learns immediately rather
  -- than after a wait; refunded by the worker if the chain produces nothing.
  credits_deducted boolean not null default false,
  created_at       timestamptz not null default now(),
  started_at       timestamptz,
  finished_at      timestamptz
);
create index draft_jobs_claim_idx on public.draft_jobs (status, created_at)
  where status = 'queued';
create index draft_jobs_lead_idx on public.draft_jobs (lead_id, created_at desc);

-- One in-flight draft per lead: a double-click must not buy two letters.
create unique index draft_jobs_one_active_per_lead
  on public.draft_jobs (lead_id)
  where status in ('queued', 'running');

alter table public.draft_jobs enable row level security;
create policy draft_jobs_select on public.draft_jobs for select
  using (org_id in (select public.auth_org_ids()));
grant select on public.draft_jobs to authenticated;
