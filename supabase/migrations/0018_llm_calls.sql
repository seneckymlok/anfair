-- Anfair · LLM call telemetry
-- Credits meter what the user is charged; this meters what the work actually
-- costs and how it behaves. Three questions it answers that nothing else can:
-- the real cost per lead the day the provider stops being free, whether the
-- free tier is throttling a user's hunt right now, and which model produced a
-- draft that later embarrassed us.
--
-- Rows are written best-effort by the LLM port: a telemetry failure must
-- never fail a paid call, so there is no foreign key to scrape_jobs or
-- drafts and every column except the timing is nullable.

create table public.llm_calls (
  id             uuid primary key default gen_random_uuid(),
  org_id         uuid references public.organizations(id) on delete set null,
  lead_id        uuid references public.leads(id) on delete set null,
  -- orchestrator_parse | draft_step_b | validate_step_c | domain_proposal | eval
  purpose        text not null,
  role           text not null check (role in ('draft', 'fast')),
  provider       text not null,
  model          text not null,
  input_tokens   int,
  output_tokens  int,
  latency_ms     int  not null,
  status         text not null check (status in ('ok', 'error')),
  -- Exception class + message, truncated. 429s land here, which is how
  -- free-tier throttling becomes visible instead of merely slow.
  error          text,
  created_at     timestamptz not null default now()
);
create index llm_calls_org_time_idx on public.llm_calls (org_id, created_at desc);
create index llm_calls_lead_idx on public.llm_calls (lead_id);
create index llm_calls_status_idx on public.llm_calls (status, created_at desc)
  where status = 'error';

alter table public.llm_calls enable row level security;
-- Read-only for the owning organization; only the service role writes.
create policy llm_calls_select on public.llm_calls for select
  using (org_id in (select public.auth_org_ids()));
grant select on public.llm_calls to authenticated;
