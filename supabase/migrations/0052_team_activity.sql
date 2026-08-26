-- Anfair · tím: kto koľko odrobil, po dňoch
--
-- scoreboard(p_org) already answers "who is where this week", and it is
-- deliberately ranked on clients rather than call volume: a score you can
-- raise by dialling faster measures the wrong thing. That is the right shape
-- for the number the team sees about each other.
--
-- It is the wrong shape for the person paying for the week. Running a calling
-- team means asking things scoreboard cannot answer: did anybody start today,
-- is Thursday always flat, does somebody ring forty and land nothing while
-- somebody else rings twelve and lands two. All of those are questions about
-- days, and scoreboard has no day axis at all.
--
-- So this returns one row per member per day, zeroes included. Zeroes are the
-- point: a day with no calls is the single most informative cell in the grid,
-- and a query that omits it makes an idle Tuesday look identical to a Tuesday
-- that has not happened yet.
--
-- OWNER ONLY, on purpose. Per-person daily call volume is a management
-- artifact. The team's own view of each other stays the weekly leaderboard,
-- which ranks on clients precisely so nobody is measured on how fast they can
-- dial; publishing this table to everybody would quietly undo that decision.

create or replace function public.team_activity(p_org uuid, p_days int default 14)
returns table (
  user_id uuid,
  username text,
  day date,
  calls bigint,
  no_answer bigint,
  not_interested bigint,
  interested bigint,
  won bigint,
  last_call_at timestamptz
)
language plpgsql
stable
security definer
set search_path to 'public'
as $$
declare
  v_days int := least(greatest(coalesce(p_days, 14), 1), 90);
  v_today date := (now() at time zone 'Europe/Bratislava')::date;
begin
  -- Aliased because `user_id` is also an OUT parameter of this function, and
  -- an unqualified reference resolves to the variable rather than the column.
  if not exists (
    select 1 from organization_members om
    where om.org_id = p_org and om.user_id = auth.uid() and om.role = 'owner'
  ) then
    raise exception 'not an owner of this organization';
  end if;

  return query
  with members as (
    select m.user_id,
           coalesce(u.raw_user_meta_data->>'username',
                    split_part(u.email, '@', 1)) as username
      from organization_members m
      join auth.users u on u.id = m.user_id
     where m.org_id = p_org
  ),
  days as (
    select d::date as day
      from generate_series(v_today - (v_days - 1), v_today, interval '1 day') d
  ),
  -- Settled calls only. An open reservation is somebody mid-conversation or a
  -- row that will expire; counting it as work done would let the number be
  -- raised by pulling cards and never answering them.
  calls_by_day as (
    select a.actor_user_id,
           (a.settled_at at time zone 'Europe/Bratislava')::date as day,
           count(*) as n,
           count(*) filter (where a.outcome = 'no_answer') as no_answer,
           count(*) filter (where a.outcome = 'not_interested') as not_interested,
           count(*) filter (where a.outcome = 'interested') as interested
      from call_attempts a
     where a.org_id = p_org
       and a.settled_at is not null
       and (a.settled_at at time zone 'Europe/Bratislava')::date
             >= v_today - (v_days - 1)
     group by 1, 2
  ),
  -- Won is a lead moving to 'won', not a call outcome: the call that lands the
  -- interest and the moment the client is actually signed are usually days
  -- apart, and it is the second one that pays.
  wins_by_day as (
    select e.actor_user_id,
           (e.created_at at time zone 'Europe/Bratislava')::date as day,
           count(*) as n
      from lead_events e
     where e.org_id = p_org
       and e.to_status = 'won'
       and (e.created_at at time zone 'Europe/Bratislava')::date
             >= v_today - (v_days - 1)
     group by 1, 2
  ),
  -- Carried on every row of a member rather than fetched separately: the panel
  -- wants "last seen" beside the day grid, and one round trip is cheaper than
  -- a second RPC for a single timestamp per person.
  last_seen as (
    select a.actor_user_id, max(a.settled_at) as at
      from call_attempts a
     where a.org_id = p_org and a.settled_at is not null
     group by 1
  )
  select m.user_id,
         m.username,
         d.day,
         coalesce(c.n, 0),
         coalesce(c.no_answer, 0),
         coalesce(c.not_interested, 0),
         coalesce(c.interested, 0),
         coalesce(w.n, 0),
         l.at
    from members m
   cross join days d
    left join calls_by_day c on c.actor_user_id = m.user_id and c.day = d.day
    left join wins_by_day  w on w.actor_user_id = m.user_id and w.day = d.day
    left join last_seen    l on l.actor_user_id = m.user_id
   order by m.username, d.day;
end;
$$;

comment on function public.team_activity(uuid, int) is
  'Per-member, per-day calling activity over the last p_days days, zeroes '
  'included. Owner only: per-person daily volume is a management view, and '
  'the team''s own scoreboard deliberately ranks on clients instead.';

revoke all on function public.team_activity(uuid, int) from public;
grant execute on function public.team_activity(uuid, int) to authenticated;
