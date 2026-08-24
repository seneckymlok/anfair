-- Anfair · the scoreboard
--
-- Two people prospecting for the same agency, and nothing on screen says how
-- either is doing. The numbers already exist -- lead_events records who moved
-- which lead to `won` and when, call_attempts records who rang whom -- so this
-- adds no tracking. It reads what a fortnight of work already wrote down.
--
-- WHAT COUNTS. A client, and nothing else. Calls and interest are shown
-- because they make a quiet week legible, but the ranking is clients: the
-- owner asked for a scoreboard that measures the thing being sold, and a
-- score you can raise by dialling faster measures the wrong thing.
--
-- THE STREAK IS DAYS WITH A SETTLED CALL, not days with a client. Clients do
-- not arrive daily and a streak that breaks every Tuesday stops meaning
-- anything by Wednesday; showing up is the part somebody controls, and it is
-- the part worth rewarding daily.
--
-- Aggregate only, by design. 0040 hides members' leads from each other, and
-- this must not be the hole in that: every column here is a count or a name,
-- so seeing that somebody won three clients this week reveals nothing about
-- which companies they are.
create or replace function public.scoreboard(p_org uuid)
returns table (
  user_id uuid,
  username text,
  clients_week bigint,
  clients_total bigint,
  calls_week bigint,
  interested_week bigint,
  streak int
)
language plpgsql
stable
security definer
set search_path to 'public'
as $$
begin
  -- Aliased because `user_id` is also an OUT parameter of this function, and
  -- an unqualified reference resolves to the variable rather than the column.
  if not exists (
    select 1 from organization_members om
    where om.org_id = p_org and om.user_id = auth.uid()
  ) then
    raise exception 'not a member of this organization';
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
  -- The week starts on Monday, which is what "this week" means to the people
  -- being counted.
  wins as (
    select e.actor_user_id,
           count(*) filter (
             where e.created_at >= date_trunc('week', now())
           ) as this_week,
           count(*) as total
      from lead_events e
     where e.org_id = p_org and e.to_status = 'won'
     group by 1
  ),
  calls as (
    select a.actor_user_id,
           count(*) filter (
             where a.settled_at >= date_trunc('week', now())
           ) as this_week,
           count(*) filter (
             where a.outcome = 'interested'
               and a.settled_at >= date_trunc('week', now())
           ) as interested
      from call_attempts a
     where a.org_id = p_org and a.settled_at is not null
     group by 1
  ),
  -- Consecutive days ending today or yesterday. Yesterday still counts so a
  -- streak is not lost to the hour before somebody's first call of the day;
  -- anything older has already broken.
  active_days as (
    select a.actor_user_id, (a.settled_at at time zone 'Europe/Bratislava')::date as d
      from call_attempts a
     where a.org_id = p_org and a.settled_at is not null
     group by 1, 2
  ),
  runs as (
    select actor_user_id, d,
           d - (row_number() over (partition by actor_user_id order by d))::int as grp
      from active_days
  ),
  streaks as (
    select actor_user_id, count(*) as len, max(d) as last_day
      from runs group by actor_user_id, grp
  )
  select m.user_id, m.username,
         coalesce(w.this_week, 0), coalesce(w.total, 0),
         coalesce(c.this_week, 0), coalesce(c.interested, 0),
         coalesce((
           select s.len::int from streaks s
            where s.actor_user_id = m.user_id
              and s.last_day >= (now() at time zone 'Europe/Bratislava')::date - 1
            order by s.last_day desc limit 1
         ), 0)
    from members m
    left join wins w on w.actor_user_id = m.user_id
    left join calls c on c.actor_user_id = m.user_id
   order by 3 desc, 5 desc, 2;
end;
$$;

comment on function public.scoreboard is
  'Per-person counts for the organization: clients this week and in total, '
  'calls and interest this week, and the current streak of days with a '
  'settled call. Aggregates only -- it must never become the hole in the '
  'per-member lead visibility rule from 0040.';


-- The live part of the scoreboard.
--
-- Without this the subscription in ScoreStrip connects, reports success and
-- never fires: a table is only broadcast if it is in the publication, and the
-- failure is silent -- exactly the shape of bug that ships looking finished.
--
-- Safe to broadcast: RLS still applies to realtime, so a subscriber receives
-- only rows their `lead_events_read` policy already lets them select, and the
-- row carries a status and an actor rather than anything about the company.
alter publication supabase_realtime add table public.lead_events;
