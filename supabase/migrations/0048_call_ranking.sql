-- Anfair · rank the queue on substance, not on when we happened to import
--
-- The complaint was that too many companies coming out of the queue have no
-- weight behind them. Measured, the ordering was the cause: `created_at asc`
-- serves the earliest-imported rows first, which are the oldest register ids,
-- and nothing else in the ordering favoured a company with anything to spend.
-- The first fifteen handed out were micro s.r.o.s with eight filed years and
-- a single contact.
--
-- DORMANCY WAS NOT THE PROBLEM, which is worth recording because it was the
-- obvious guess. Of 520 callable companies checked against their filing
-- history, 484 filed for 2025 and only 17 stopped before 2024. Filtering on
-- liveness alone would have removed 7% and changed nothing about the
-- complaint. It is still applied below, because seven percent of somebody's
-- morning is worth not wasting, but it is not the fix.
--
-- WHAT ACTUALLY SEPARATES A BUSINESS FROM A SHELL, measured over the 9 210
-- callable companies:
--
--   won a public tender          91    rare and conclusive; the state paid them
--   four or more contacts     1 901    a switchboard, not a mobile number
--   a role-labelled address   4 718    obchod@ or info@ means departments
--   fifteen+ filed years         70    too rare to rank on, fine as a tiebreak
--
-- Scored rather than filtered, because each of these is evidence and none is a
-- requirement: a good prospect with one contact should still be reachable
-- once the better ones are gone. The weights are ordered by how much each
-- narrows the field, and a weak website still counts -- it is the reason for
-- the call, so a strong company with a healthy site ranks below a strong
-- company with a failing one.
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
  order by
    (case when exists (select 1 from procurement_awards pa
                       where pa.country = c.country and pa.winner_ico = c.ico)
          then 40 else 0 end)
    + (case when (select count(*) from contacts ct
                  where ct.company_id = c.id) >= 4 then 20 else 0 end)
    + (case when exists (select 1 from contacts ct
                         where ct.company_id = c.id and ct.role is not null)
            then 10 else 0 end)
    + (case when (c.site_signals->>'tech_weak')::boolean then 15 else 0 end)
    + least(coalesce((c.raw->>'statement_count')::int, 0), 20)
    desc,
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
         c.nace_code,
         v_attempt
    from companies c where c.id = v_company;
end;
$$;
