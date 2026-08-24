-- Anfair · a category filter on the calling queue
--
-- The queue hands out whoever is next, which is right by default and wrong
-- when somebody has a reason to work one trade for an hour -- they have just
-- learned the objections for builders, or a colleague is calling restaurants
-- this week. One narrowing, chosen once, kept until changed.
--
-- Two functions rather than one, because the chips and the hand-out are
-- different questions. `call_categories` answers "what is worth offering",
-- and it answers it from the *callable* pool -- a division with no phone
-- numbers behind it must never appear, or the first thing the filter does is
-- empty the screen.
create or replace function public.call_categories(p_org uuid)
returns table (division text, n bigint)
language sql
stable
security definer
set search_path to 'public'
as $$
  select left(c.nace_code, 2) as division, count(distinct c.id) as n
    from companies c
   where c.country = 'SK'
     and c.nace_code is not null
     and c.name !~* 'v likvid|v konkurz'
     and exists (select 1 from contacts ct
                 where ct.company_id = c.id and ct.kind = 'phone')
     and not exists (select 1 from leads l
                     where l.org_id = p_org and l.company_id = c.id)
     and not exists (select 1 from do_not_contact d
                     where d.org_id = p_org and d.company_id = c.id)
     and exists (select 1 from organization_members m
                 where m.org_id = p_org and m.user_id = auth.uid())
   group by 1
   having count(distinct c.id) >= 20
   order by n desc;
$$;

comment on function public.call_categories is
  'Divisions worth offering as a filter: those with at least twenty companies '
  'still callable for this organization. Counts exclude what is already a '
  'lead or refused, so a chip never advertises a number that vanishes when '
  'pressed.';

-- The hand-out takes the chosen division, or null for everybody. Prefix
-- matching on the first two characters, which is what a NACE division is.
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
    and not exists (select 1 from call_attempts a
                    where a.org_id = p_org and a.company_id = c.id
                      and a.settled_at is null)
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

-- The single-argument form is gone, replaced by a default. Dropping it keeps
-- one definition of the hand-out rule rather than two that can drift.
drop function if exists public.next_call(uuid);
