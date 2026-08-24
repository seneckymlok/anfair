-- Anfair · the calling queue
--
-- Everything so far produces a company worth calling. Nothing hands one to a
-- person. The book (/kniha) is a library -- it answers "what do I know about
-- this company", which is the wrong question when somebody has an hour and a
-- phone. The right question is "who do I call next", and it should have
-- exactly one answer at a time.
--
-- ONE TABLE, THREE JOBS. `call_attempts` is the reservation, the history and
-- the scoreboard's source, and it is one table because those are the same
-- fact seen at different moments: this person was handed this company at this
-- time, and this is what came of it.
--
--   outcome null  -- handed out, not yet settled. This is the reservation:
--                    two people must never be given the same company, and a
--                    row written at hand-out time is what makes that a
--                    database guarantee rather than a hope.
--   'no_answer'      nobody picked up. Comes back after a cooling-off.
--   'not_interested' a person said no. Never comes back.
--   'interested'     becomes a lead, assigned to whoever called.
--
-- Deliberately not a status on `companies`. A company is shared by the whole
-- organisation and outlives any one call; who rang it and what happened is a
-- fact about the call, not about the company. Putting it on the company would
-- also make "Janka rang, Zuzka rang later" unrepresentable.
create table public.call_attempts (
  id             uuid primary key default gen_random_uuid(),
  org_id         uuid not null references public.organizations(id) on delete cascade,
  company_id     uuid not null references public.companies(id) on delete cascade,
  actor_user_id  uuid references auth.users(id) on delete set null,
  outcome        text check (outcome in ('no_answer', 'not_interested', 'interested')),
  note           text,
  created_at     timestamptz not null default now(),
  settled_at     timestamptz
);

comment on table public.call_attempts is
  'One row per company handed to a person to call. Written at hand-out time '
  'with a null outcome, which is what reserves it; updated when they say what '
  'happened. Also the scoreboard''s source -- who called how much, and when.';

-- The queue's own question: which companies are spoken for. Partial on
-- unsettled rows because that is the set the hand-out has to exclude, and it
-- stays small -- at most one row per person in flight.
create index call_attempts_open_idx
  on public.call_attempts (org_id, company_id)
  where settled_at is null;

-- History per company (has this been rung before, and how did it go) and per
-- person (the scoreboard, and the streak).
create index call_attempts_company_idx on public.call_attempts (company_id, created_at desc);
create index call_attempts_actor_idx on public.call_attempts (org_id, actor_user_id, created_at desc);

alter table public.call_attempts enable row level security;

-- Everyone in the organisation reads all attempts. That is deliberate and it
-- is what makes the scoreboard possible without a second, aggregate-only
-- path: an attempt row carries no company detail beyond the id, so seeing
-- that Zuzka made eleven calls yesterday reveals none of her pipeline. The
-- companies behind those ids stay behind the leads policy from 0040.
create policy call_attempts_select on public.call_attempts for select
  using (org_id in (select auth_org_ids()));

-- You write your own attempts, and only your own: the scoreboard is only
-- worth anything if nobody can record a call somebody else made.
create policy call_attempts_insert on public.call_attempts for insert
  with check (
    org_id in (select auth_org_ids()) and actor_user_id = auth.uid()
  );

create policy call_attempts_update on public.call_attempts for update
  using (org_id in (select auth_org_ids()) and actor_user_id = auth.uid())
  with check (org_id in (select auth_org_ids()) and actor_user_id = auth.uid());


-- The weekly target the progress ring counts against.
--
-- A number the owner can change, because the right one is a judgement about
-- these two people and this month, not something this schema can know. Three
-- is a starting point, not a claim.
alter table public.organizations
  add column weekly_client_target smallint not null default 3;

comment on column public.organizations.weekly_client_target is
  'Clients per person per week the dashboard measures progress against. '
  'Owner-editable; the default is a starting point rather than a finding.';


-- Hand out the next company to call, and reserve it in the same breath.
--
-- One function rather than a query plus an insert, because between those two
-- statements two people can be handed the same company -- and a shared pool
-- where both ring the same business on the same morning is the specific
-- embarrassment this whole design exists to avoid. `for update skip locked`
-- makes concurrent callers step over each other's row instead of queueing on
-- it, so the second caller gets the next company rather than waiting.
--
-- SECURITY DEFINER because it reads `companies` and `contacts`, which a member
-- can otherwise only see through a lead. The org is not taken on trust: it is
-- checked against the caller's own membership before anything is handed out.
--
-- Ordering is prequalify's own prior -- a site already graded weak is a
-- company with something to talk about -- then oldest in the pool, so the
-- queue drains in a stable order rather than shuffling under people.
create or replace function public.next_call(p_org uuid)
returns table (
  company_id uuid,
  name text,
  municipality text,
  website_url text,
  phone text,
  tech_weak boolean,
  footer_year text,
  https boolean,
  attempt_id uuid
)
language plpgsql
security definer
set search_path to 'public'
as $$
declare
  v_company uuid;
  v_attempt uuid;
begin
  if not exists (
    select 1 from organization_members
    where org_id = p_org and user_id = auth.uid()
  ) then
    raise exception 'not a member of this organization';
  end if;

  select c.id into v_company
  from companies c
  where c.country = 'SK'
    and c.name !~* 'v likvid|v konkurz'
    and exists (select 1 from contacts ct
                where ct.company_id = c.id and ct.kind = 'phone')
    -- Already a lead: it belongs to somebody's pipeline, not to the queue.
    and not exists (select 1 from leads l
                    where l.org_id = p_org and l.company_id = c.id)
    and not exists (select 1 from do_not_contact d
                    where d.org_id = p_org and d.company_id = c.id)
    -- Handed to somebody and not yet settled.
    and not exists (select 1 from call_attempts a
                    where a.org_id = p_org and a.company_id = c.id
                      and a.settled_at is null)
    -- Rang recently and nobody picked up: give them two days before trying
    -- again, and give up after three tries. A fourth call to a number that
    -- has never answered is a call not made to somebody who would.
    and not exists (select 1 from call_attempts a
                    where a.org_id = p_org and a.company_id = c.id
                      and a.outcome = 'no_answer'
                      and a.settled_at > now() - interval '2 days')
    and (select count(*) from call_attempts a
         where a.org_id = p_org and a.company_id = c.id
           and a.outcome = 'no_answer') < 3
  order by (c.site_signals->>'tech_weak')::boolean desc nulls last,
           c.created_at asc
  limit 1
  for update of c skip locked;

  if v_company is null then
    return;
  end if;

  insert into call_attempts (org_id, company_id, actor_user_id)
  values (p_org, v_company, auth.uid())
  returning id into v_attempt;

  return query
  select c.id, c.name, c.municipality, c.website_url,
         (select ct.value from contacts ct
           where ct.company_id = c.id and ct.kind = 'phone'
           order by case ct.confidence when 'high' then 0
                                       when 'medium' then 1 else 2 end
           limit 1),
         (c.site_signals->>'tech_weak')::boolean,
         c.site_signals->>'footer_year',
         (c.site_signals->>'https')::boolean,
         v_attempt
    from companies c where c.id = v_company;
end;
$$;

comment on function public.next_call is
  'Hands out the next company to call and reserves it atomically. Returns no '
  'rows when the queue is empty.';
