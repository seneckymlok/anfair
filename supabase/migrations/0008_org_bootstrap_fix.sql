-- Anfair · fix: creating an organization via a plain INSERT ... RETURNING silently 403s
--
-- Postgres RLS applies the SELECT policy's USING clause to rows returned by INSERT ... RETURNING,
-- not only the INSERT policy's WITH CHECK. org_select's USING clause requires the caller to
-- already be a member (via auth_org_ids()), which is impossible for a brand-new organization: the
-- membership row that would grant visibility doesn't exist until after this insert. A plain
-- `insert into organizations (...) returning id`, run as the authenticated user, fails every time
-- for a genuinely new signup, regardless of the WITH CHECK passing.
--
-- Fix: do both inserts (the org, and the creator's owner membership) inside one security-definer
-- function. Internally it bypasses RLS entirely (that's what security definer means here), so the
-- RETURNING-visibility problem never arises; the only thing crossing the RLS boundary is the
-- scalar uuid this function returns, not a table row.

create function public.create_organization(p_name text, p_slug text)
returns uuid
language plpgsql security definer set search_path = public as $$
declare
  v_org uuid;
begin
  if auth.uid() is null then
    raise exception 'must be signed in to create an organization';
  end if;

  insert into organizations (name, slug) values (p_name, p_slug)
  returning id into v_org;

  insert into organization_members (org_id, user_id, role)
  values (v_org, auth.uid(), 'owner');

  return v_org;
end $$;

grant execute on function public.create_organization(text, text) to authenticated;

-- The members_bootstrap policy and the old plain-insert path on organizations are no longer the
-- supported way to create an org; org creation goes through create_organization() exclusively.
-- The org_insert/members_bootstrap policies stay in place (harmless, and members_bootstrap still
-- guards direct membership inserts if anything ever needs one outside this function), but
-- apps/web's org-creation flow calls this RPC, not a raw insert.
comment on function public.create_organization(text, text) is
  'The only supported way to create an organization. Bypasses the INSERT...RETURNING RLS visibility gap by doing both inserts internally and returning a scalar id.';
