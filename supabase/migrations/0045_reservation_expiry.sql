-- Anfair · a reservation that nobody settles has to expire
--
-- 0042 reserves a company by writing an unsettled attempt row, and the queue
-- skips anything with one. That is what stops two people ringing the same
-- business. It is also, as written, permanent: somebody who opens a card and
-- closes the tab takes that company out of the pool for good.
--
-- Not hypothetical. Measured on the live queue after the first day of real
-- use: 15 companies were held by unsettled rows -- 13 from one person between
-- 17:04 and 17:51 -- against 3 that actually reached an outcome. Four in five
-- hand-outs leaked. At that rate the callable pool shrinks faster than the
-- ingest fills it.
--
-- Thirty minutes. Long enough that nobody loses a card to a slow call or a
-- long conversation, short enough that an abandoned one comes back the same
-- morning. The row is left in place rather than deleted: "handed out, never
-- answered for" is a true thing about that moment, and the scoreboard already
-- counts settled attempts only.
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
    and not exists (select 1 from leads l
                    where l.org_id = p_org and l.company_id = c.id)
    and not exists (select 1 from do_not_contact d
                    where d.org_id = p_org and d.company_id = c.id)
    -- Held by somebody right now. Expires, so a closed tab costs one company
    -- for half an hour rather than for ever.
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
         c.nace_code,
         v_attempt
    from companies c where c.id = v_company;
end;
$$;

-- The partial index in 0042 covered every unsettled row; the query now also
-- filters on age, so the index should carry it.
drop index if exists call_attempts_open_idx;
create index call_attempts_open_idx
  on public.call_attempts (org_id, company_id, created_at)
  where settled_at is null;
