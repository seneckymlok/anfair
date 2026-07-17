-- Anfair · credit system
-- See docs/BILLING.md. deduct_credits/refund_credits are the only sanctioned way to move a
-- wallet's balance; application code must never update internal_wallets directly.

create table public.internal_wallets (
  org_id          uuid primary key references public.organizations(id) on delete cascade,
  balance_credits int not null default 0 check (balance_credits >= 0),
  updated_at      timestamptz not null default now()
);

create table public.credit_ledger (
  id            uuid primary key default gen_random_uuid(),
  org_id        uuid not null references public.organizations(id) on delete cascade,
  delta         int not null,
  reason        text not null,
  ref_type      text,
  ref_id        uuid,
  balance_after int not null,
  created_at    timestamptz not null default now()
);
create index credit_ledger_org_idx on public.credit_ledger (org_id, created_at desc);

create table public.credit_costs (
  action_key  text primary key,
  credits     int not null,
  description text not null
);

insert into credit_costs (action_key, credits, description) values
  ('scrape.registry_lookup',    1, 'ARES/RPO registry lookup for one company'),
  ('scrape.financial_growth',   3, 'registeruz.sk financial statement pull and growth computation'),
  ('scrape.ad_pixel_detect',    2, 'Google Ads / Meta Ads pixel detection on a homepage'),
  ('scrape.tech_failure_grade', 5, 'Lighthouse mobile score, HTTPS, and tech stack fingerprint'),
  ('ai.orchestrator_parse',     1, 'Haiku call resolving a natural-language prompt into a lens request'),
  ('ai.draft_step_b',          15, 'Opus call drafting one outreach email'),
  ('ai.validate_step_c',        3, 'Haiku call validating one draft against its facts');

create table public.subscription_plans (
  id              uuid primary key default gen_random_uuid(),
  name            text not null,
  monthly_credits int not null,
  price_id_stripe text,
  created_at      timestamptz not null default now()
);

-- security definer on purpose: authenticated users have no direct INSERT/UPDATE grant on
-- internal_wallets or credit_ledger (only SELECT), so these functions are the only way a balance
-- can move. Because that bypasses RLS internally, each function explicitly checks the caller is a
-- member of p_org before touching anything, closing the classic security-definer footgun.
create function public.deduct_credits(
  p_org uuid, p_action_key text, p_ref_type text default null, p_ref_id uuid default null
) returns int
language plpgsql security definer set search_path = public as $$
declare
  v_cost int;
  v_balance int;
begin
  -- Only enforced when a live user session is present (auth.uid() is set). Trusted backend
  -- code (the orchestrator refunding a failed job) runs as service_role with no user session at
  -- all, auth.uid() is null there, and is trusted by definition since it required the service key.
  if auth.uid() is not null and not exists (
    select 1 from organization_members where org_id = p_org and user_id = auth.uid()
  ) then
    raise exception 'not a member of this organization';
  end if;

  select credits into v_cost from credit_costs where action_key = p_action_key;
  if v_cost is null then raise exception 'unknown credit action: %', p_action_key; end if;

  update internal_wallets set balance_credits = balance_credits - v_cost, updated_at = now()
    where org_id = p_org and balance_credits >= v_cost
    returning balance_credits into v_balance;

  if v_balance is null then
    raise exception 'insufficient_credits' using errcode = 'P0001';
  end if;

  insert into credit_ledger (org_id, delta, reason, ref_type, ref_id, balance_after)
  values (p_org, -v_cost, p_action_key, p_ref_type, p_ref_id, v_balance);

  return v_balance;
end $$;

create function public.refund_credits(
  p_org uuid, p_action_key text, p_ref_type text default null, p_ref_id uuid default null
) returns int
language plpgsql security definer set search_path = public as $$
declare
  v_cost int;
  v_balance int;
begin
  -- Only enforced when a live user session is present (auth.uid() is set). Trusted backend
  -- code (the orchestrator refunding a failed job) runs as service_role with no user session at
  -- all, auth.uid() is null there, and is trusted by definition since it required the service key.
  if auth.uid() is not null and not exists (
    select 1 from organization_members where org_id = p_org and user_id = auth.uid()
  ) then
    raise exception 'not a member of this organization';
  end if;

  select credits into v_cost from credit_costs where action_key = p_action_key;
  if v_cost is null then raise exception 'unknown credit action: %', p_action_key; end if;

  update internal_wallets set balance_credits = balance_credits + v_cost, updated_at = now()
    where org_id = p_org
    returning balance_credits into v_balance;

  insert into credit_ledger (org_id, delta, reason, ref_type, ref_id, balance_after)
  values (p_org, v_cost, 'refund:' || p_action_key, p_ref_type, p_ref_id, v_balance);

  return v_balance;
end $$;

-- Every organization gets a wallet the moment it's created; balance starts at 0 until a top-up
-- (real Stripe checkout, or a manual local-dev credit) lands.
create function public.handle_new_org()
returns trigger language plpgsql security definer set search_path = public as $$
begin
  insert into internal_wallets (org_id, balance_credits) values (new.id, 0);
  return new;
end $$;

create trigger on_org_created
  after insert on public.organizations
  for each row execute function public.handle_new_org();

alter table public.internal_wallets   enable row level security;
alter table public.credit_ledger      enable row level security;
alter table public.credit_costs       enable row level security;
alter table public.subscription_plans enable row level security;

create policy wallets_read on public.internal_wallets for select
  using (org_id in (select public.auth_org_ids()));
create policy ledger_read on public.credit_ledger for select
  using (org_id in (select public.auth_org_ids()));
create policy costs_read on public.credit_costs for select
  using (auth.uid() is not null);
create policy plans_read on public.subscription_plans for select
  using (auth.uid() is not null);

-- Wallet balance and the ledger only ever change through deduct_credits/refund_credits (security
-- definer, with the explicit membership check above standing in for RLS on their internal writes)
-- or the service role directly (Stripe webhook, once wired). No direct authenticated
-- insert/update/delete grant on either table.
grant select on public.internal_wallets, public.credit_ledger, public.credit_costs, public.subscription_plans
  to authenticated;
grant execute on function public.deduct_credits(uuid, text, text, uuid) to authenticated;
grant execute on function public.refund_credits(uuid, text, text, uuid) to authenticated;
