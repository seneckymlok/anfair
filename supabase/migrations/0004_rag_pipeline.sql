-- Anfair · anti-hallucination 3-step chain
-- See docs/RAG_PIPELINE.md. extraction_facts is code-written only, never by an LLM; that is the
-- actual guardrail Step B and Step C are built around.

create table public.extraction_facts (
  id           uuid primary key default gen_random_uuid(),
  lead_id      uuid not null references public.leads(id) on delete cascade,
  facts        jsonb not null,
  source_urls  text[] not null default '{}',
  extracted_at timestamptz not null default now()
);
create index extraction_facts_lead_idx on public.extraction_facts (lead_id, extracted_at desc);

create table public.drafts (
  id             uuid primary key default gen_random_uuid(),
  lead_id        uuid not null references public.leads(id) on delete cascade,
  facts_id       uuid not null references public.extraction_facts(id),
  attempt_number int not null default 1,
  draft_text     text not null,
  model          text not null default 'claude-opus-4-8',
  created_at     timestamptz not null default now()
);
create index drafts_lead_idx on public.drafts (lead_id, created_at desc);

create type public.validation_result as enum ('valid', 'invalid', 'error');

create table public.draft_validations (
  id                 uuid primary key default gen_random_uuid(),
  draft_id           uuid not null references public.drafts(id) on delete cascade,
  result             public.validation_result not null,
  unsupported_claims jsonb not null default '[]',
  model              text not null default 'claude-haiku-4-5',
  created_at         timestamptz not null default now()
);
create index draft_validations_draft_idx on public.draft_validations (draft_id);

alter table public.extraction_facts   enable row level security;
alter table public.drafts             enable row level security;
alter table public.draft_validations  enable row level security;

-- All three tables are reached through their lead, so RLS mirrors the leads policy via a join
-- rather than storing org_id redundantly on every row.
create policy extraction_facts_all on public.extraction_facts for all
  using (lead_id in (select id from leads where org_id in (select public.auth_org_ids())))
  with check (lead_id in (select id from leads where org_id in (select public.auth_org_ids())));

create policy drafts_all on public.drafts for all
  using (lead_id in (select id from leads where org_id in (select public.auth_org_ids())))
  with check (lead_id in (select id from leads where org_id in (select public.auth_org_ids())));

create policy draft_validations_all on public.draft_validations for all
  using (draft_id in (
    select d.id from drafts d join leads l on l.id = d.lead_id
    where l.org_id in (select public.auth_org_ids())
  ))
  with check (draft_id in (
    select d.id from drafts d join leads l on l.id = d.lead_id
    where l.org_id in (select public.auth_org_ids())
  ));

grant select, insert, update, delete on
  public.extraction_facts, public.drafts, public.draft_validations
to authenticated;
