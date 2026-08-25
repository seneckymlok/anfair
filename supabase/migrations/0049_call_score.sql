-- Anfair · precompute the ranking, because the queue is worked by hand
--
-- 0048 ranked the queue on substance and got the right companies out: the head
-- of the queue went from micro s.r.o.s with eight filed years to Slovalco,
-- Arca Investments and tender winners. It also made every hand-out compute
-- three correlated subqueries across roughly nine thousand candidate rows
-- before sorting them. Measured: 1 089ms cold, 240-320ms warm.
--
-- That is the wrong place to spend it. Somebody works this queue forty times
-- an hour and waits for each card; the inputs to the score change when a
-- contact is discovered or a site is graded, which is a few times a day. So
-- the score is computed on that schedule instead and read from a column.
alter table public.companies add column call_score smallint;

comment on column public.companies.call_score is
  'Precomputed queue ranking: tender 40, four-plus contacts 20, a '
  'role-labelled address 10, a weak site 15, plus one per filed year to a cap '
  'of 20. Refreshed by the scheduler; never written by hand. Null means not '
  'yet scored, which sorts last rather than first.';

-- The queue's only ordering. Partial on companies that can be rung at all,
-- which is the set this exists to sort.
create index companies_call_score_idx
  on public.companies (call_score desc nulls last, created_at)
  where website_url is not null;

-- The same arithmetic 0048 spelled out inline, in one place so the column and
-- the intent cannot drift.
create or replace function public.refresh_call_scores(p_limit int default 50000)
returns int
language plpgsql
security definer
set search_path to 'public'
as $$
declare
  n int;
begin
  with scored as (
    select c.id,
           (case when exists (select 1 from procurement_awards pa
                              where pa.country = c.country
                                and pa.winner_ico = c.ico)
                 then 40 else 0 end)
         + (case when (select count(*) from contacts ct
                       where ct.company_id = c.id) >= 4 then 20 else 0 end)
         + (case when exists (select 1 from contacts ct
                              where ct.company_id = c.id
                                and ct.role is not null)
                 then 10 else 0 end)
         + (case when (c.site_signals->>'tech_weak')::boolean
                 then 15 else 0 end)
         + least(coalesce((c.raw->>'statement_count')::int, 0), 20) as score
      from companies c
      -- Only companies somebody could be handed. Scoring the whole pool would
      -- be 375 000 rows to rank nine thousand.
     where exists (select 1 from contacts ct where ct.company_id = c.id)
     limit p_limit
  )
  update companies c
     set call_score = s.score
    from scored s
   where c.id = s.id
     and c.call_score is distinct from s.score;
  get diagnostics n = row_count;
  return n;
end;
$$;

comment on function public.refresh_call_scores is
  'Recomputes call_score for companies that have any contact. Only writes rows '
  'whose score actually changed, so a no-op pass costs a scan rather than a '
  'table rewrite.';

insert into scheduled_jobs (key, interval_seconds) values
  ('call_score_refresh', 3600)
on conflict (key) do nothing;
create or replace function public.next_call(p_org uuid, p_division text default null)
returns table (
  company_id uuid,
  name text,
  municipality text,
  website_url text,
  phone text,
  tech_weak boolean,
  footer_year text,
  https boolean,
  nace_code text,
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
    -- Redundant as a filter and essential as a hint: every one of the 11 207
    -- companies with a phone has a website, because that is where the phone
    -- was read. Saying so lets the planner use companies_call_score_idx,
    -- which is partial on exactly this. Without it the queue materialised
    -- five thousand rows and sorted them on every hand-out.
    and c.website_url is not null
    and c.name !~* 'v likvid|v konkurz'
    and (p_division is null or left(c.nace_code, 2) = p_division)
    and exists (select 1 from contacts ct
                where ct.company_id = c.id and ct.kind = 'phone')
    -- Stopped filing. Only excludes companies actually looked up: a null
    -- `statements_checked_at` means nobody has asked yet, which is not the
    -- same as a company that files nothing, and treating it as such would
    -- empty the queue.
    and not (
      c.statements_checked_at is not null
      and coalesce(c.last_statement_period, '0000') < '2023'
    )
    and not exists (select 1 from leads l
                    where l.org_id = p_org and l.company_id = c.id)
    and not exists (select 1 from do_not_contact d
                    where d.org_id = p_org and d.company_id = c.id)
    and not exists (select 1 from call_attempts a
                    where a.org_id = p_org and a.company_id = c.id
                      and a.settled_at is null
                      and a.created_at > now() - interval '30 minutes')
    and not exists (select 1 from call_attempts a
                    where a.org_id = p_org and a.company_id = c.id
                      and a.outcome = 'no_answer'
                      and a.settled_at > now() - interval '2 days')
    and (select count(*) from call_attempts a
         where a.org_id = p_org and a.company_id = c.id
           and a.outcome = 'no_answer') < 3
  -- One indexed column instead of three correlated subqueries per candidate.
  -- See refresh_call_scores: the arithmetic is unchanged, it simply happens on
  -- the scheduler's clock rather than while somebody waits for a card.
  order by c.call_score desc nulls last, c.created_at asc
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
         c.nace_code,
         v_attempt
    from companies c where c.id = v_company;
end;
$$;
