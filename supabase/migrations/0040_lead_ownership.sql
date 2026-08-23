-- Anfair · leads get an owner, and members stop seeing each other's work
--
-- Until now a lead belonged to an organization and to nobody in particular.
-- With one person using the product that was the same thing. With three -- an
-- owner and two people prospecting -- it stops being: there is no "Janka's
-- lead", so work cannot be divided, effort cannot be attributed, and two
-- people can call the same company on the same morning.
--
-- `assigned_to` is that missing fact. Nullable on purpose: an unassigned lead
-- is the shared pool everyone draws from, and claiming one is what moves it
-- out. A lead nobody claimed is not an error state.
alter table public.leads
  add column assigned_to uuid references auth.users(id) on delete set null;

comment on column public.leads.assigned_to is
  'Who is working this lead. Null means unclaimed -- the shared pool. Set by '
  'claiming, and the basis of both the visibility rule below and every '
  'per-person number the scoreboard reports.';

-- The claim queue and the "my leads" view are the same two questions asked of
-- this index.
create index leads_assigned_idx on public.leads (org_id, assigned_to, updated_at desc);


-- Who may see what.
--
-- The old policy was one line -- everyone in the org sees everything in it --
-- which is right for a single-person org and wrong the moment there is a team
-- whose members should not read each other's pipeline. The rule now:
--
--   owner   sees everything in the organization
--   member  sees the leads assigned to them, plus the unclaimed pool
--
-- The unclaimed part is not a leak: those are leads nobody owns and anybody
-- may take. Hiding them would leave members with nothing to claim.
--
-- Note this constrains the *browser* only. The orchestrator connects as the
-- database owner and bypasses RLS entirely -- hunts, the worker and the
-- scheduler are unaffected by anything here.
create or replace function public.auth_is_org_owner(org uuid)
returns boolean
language sql
stable
security definer
set search_path to 'public'
as $$
  select exists (
    select 1 from organization_members
    where org_id = org and user_id = auth.uid() and role = 'owner'
  )
$$;

comment on function public.auth_is_org_owner is
  'True when the caller owns this organization. SECURITY DEFINER because it '
  'reads organization_members, which the caller may not select directly.';

drop policy if exists leads_all on public.leads;

-- Visible: mine, unclaimed, or everything when I own the place.
create policy leads_select on public.leads for select
  using (
    org_id in (select auth_org_ids())
    and (
      public.auth_is_org_owner(org_id)
      or assigned_to = auth.uid()
      or assigned_to is null
    )
  );

create policy leads_insert on public.leads for insert
  with check (org_id in (select auth_org_ids()));

-- `using` gates which row may be touched, `with check` what it may become.
-- Together they allow exactly two moves for a member: work a lead already
-- theirs, or claim an unclaimed one. Handing a lead to somebody else fails the
-- check, so a member cannot dump work on the other -- only the owner can
-- reassign.
create policy leads_update on public.leads for update
  using (
    org_id in (select auth_org_ids())
    and (
      public.auth_is_org_owner(org_id)
      or assigned_to = auth.uid()
      or assigned_to is null
    )
  )
  with check (
    org_id in (select auth_org_ids())
    and (public.auth_is_org_owner(org_id) or assigned_to = auth.uid())
  );

-- Deleting is bounded by the same visibility: you cannot delete what you
-- cannot see, so a member can only ever remove their own or an unclaimed one.
create policy leads_delete on public.leads for delete
  using (
    org_id in (select auth_org_ids())
    and (
      public.auth_is_org_owner(org_id)
      or assigned_to = auth.uid()
      or assigned_to is null
    )
  );
