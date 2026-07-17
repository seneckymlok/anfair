-- Anfair · core tenancy
-- Same proven pattern as STP OS (RLS via a security-definer membership lookup), written fresh here
-- since Anfair shares no runtime or database with it.

create type public.org_role as enum ('owner', 'admin', 'member');

create table public.organizations (
  id          uuid primary key default gen_random_uuid(),
  name        text not null,
  slug        text not null unique,
  created_at  timestamptz not null default now()
);

create table public.organization_members (
  org_id      uuid not null references public.organizations(id) on delete cascade,
  user_id     uuid not null references auth.users(id) on delete cascade,
  role        public.org_role not null default 'member',
  created_at  timestamptz not null default now(),
  primary key (org_id, user_id)
);

create function public.auth_org_ids()
returns setof uuid
language sql stable security definer set search_path = public as
$$ select org_id from organization_members where user_id = auth.uid() $$;

create function public.auth_has_role(p_org uuid, p_roles public.org_role[])
returns boolean
language sql stable security definer set search_path = public as
$$ select exists (
     select 1 from organization_members
     where org_id = p_org and user_id = auth.uid() and role = any(p_roles)
   ) $$;

alter table public.organizations        enable row level security;
alter table public.organization_members enable row level security;

create policy org_select on public.organizations for select
  using (id in (select public.auth_org_ids()));
create policy org_update on public.organizations for update
  using (public.auth_has_role(id, array['owner','admin']::org_role[]));
create policy org_insert on public.organizations for insert
  with check (auth.uid() is not null);

create policy members_select on public.organization_members for select
  using (org_id in (select public.auth_org_ids()));
create policy members_manage on public.organization_members for all
  using (public.auth_has_role(org_id, array['owner','admin']::org_role[]));
create policy members_bootstrap on public.organization_members for insert
  with check (
    user_id = auth.uid() and role = 'owner'
    and not exists (select 1 from organization_members m where m.org_id = org_id)
  );

grant usage on schema public to anon, authenticated, service_role;
grant select, insert, update, delete on public.organizations, public.organization_members to authenticated;
grant all on all tables in schema public to service_role;
grant execute on function public.auth_org_ids() to authenticated;
grant execute on function public.auth_has_role(uuid, public.org_role[]) to authenticated;

alter default privileges in schema public grant select, insert, update, delete on tables to authenticated;
alter default privileges in schema public grant all on tables to service_role;
