# Credit system

No BYOK. Every organization has one wallet; every metered action has a fixed credit cost, checked
and deducted atomically before the action runs, never after. Stripe is stubbed: the schema and the
middleware are real and testable today, the actual checkout/webhook wiring waits for a real Stripe
account and agreed price points.

## Schema

```sql
create table public.internal_wallets (
  org_id          uuid primary key references public.organizations(id) on delete cascade,
  balance_credits int not null default 0 check (balance_credits >= 0),
  updated_at      timestamptz not null default now()
);

-- Append-only source of truth. internal_wallets.balance_credits is a cached derived value kept in
-- sync by deduct_credits()/add_credits() below; never write to it directly from application code.
create table public.credit_ledger (
  id            uuid primary key default gen_random_uuid(),
  org_id        uuid not null references public.organizations(id) on delete cascade,
  delta         int not null,                 -- negative for spend, positive for top-ups/refunds
  reason        text not null,                 -- action_key, or 'stripe_topup', or 'refund:<action_key>'
  ref_type      text,                          -- e.g. 'scrape_job', 'draft'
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
  ('scrape.registry_lookup',   1,  'ARES/RPO registry lookup for one company'),
  ('scrape.financial_growth',  3,  'registeruz.sk financial statement pull and growth computation'),
  ('scrape.ad_pixel_detect',   2,  'Google Ads / Meta Ads pixel detection on a homepage'),
  ('scrape.tech_failure_grade',5,  'Lighthouse mobile score, HTTPS, and tech stack fingerprint'),
  ('ai.orchestrator_parse',    1,  'Haiku call resolving a natural-language prompt into a lens request'),
  ('ai.draft_step_b',         15,  'Opus call drafting one outreach email'),
  ('ai.validate_step_c',       3,  'Haiku call validating one draft against its facts');

-- Stripe stub: what a subscription tier actually buys. price_id_stripe stays null until a real
-- Stripe account and Price objects exist; nothing in the credit system depends on it being set.
create table public.subscription_plans (
  id              uuid primary key default gen_random_uuid(),
  name            text not null,
  monthly_credits int not null,
  price_id_stripe text,
  created_at      timestamptz not null default now()
);
```

## Atomic deduct and refund

The check-then-deduct has to be one transaction, or two concurrent requests can both pass a balance
check that only one of them should have passed.

```sql
-- security definer on purpose: authenticated users get only SELECT on internal_wallets and
-- credit_ledger, never a direct insert/update grant, so these functions are the only way a
-- balance can move. Because that bypasses RLS internally, each function explicitly checks the
-- caller belongs to p_org whenever a live user session exists (auth.uid() is not null). Backend
-- code refunding a failed job later runs as service_role with no user session at all, so
-- auth.uid() is null there and the check is skipped, trusted by definition since reaching this
-- function at all already required the service key.
create function public.deduct_credits(p_org uuid, p_action_key text, p_ref_type text default null, p_ref_id uuid default null)
returns int  -- returns the new balance; raises if insufficient
language plpgsql security definer set search_path = public as $$
declare
  v_cost int;
  v_balance int;
begin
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

create function public.refund_credits(p_org uuid, p_action_key text, p_ref_type text default null, p_ref_id uuid default null)
returns int
language plpgsql security definer set search_path = public as $$
declare
  v_cost int;
  v_balance int;
begin
  if auth.uid() is not null and not exists (
    select 1 from organization_members where org_id = p_org and user_id = auth.uid()
  ) then
    raise exception 'not a member of this organization';
  end if;

  select credits into v_cost from credit_costs where action_key = p_action_key;
  update internal_wallets set balance_credits = balance_credits + v_cost, updated_at = now()
    where org_id = p_org
    returning balance_credits into v_balance;

  insert into credit_ledger (org_id, delta, reason, ref_type, ref_id, balance_after)
  values (p_org, v_cost, 'refund:' || p_action_key, p_ref_type, p_ref_id, v_balance);

  return v_balance;
end $$;
```

Refund on scraper/AI failure, not just on cancellation — a user should never pay for a call that
errored out before producing a usable result. Every worker that calls `deduct_credits` wraps its
actual work in a try/except that calls `refund_credits` on failure with the same `action_key`.
That refund call runs from backend code under the service role, which is exactly why the
membership check above only fires when a user session is present: a background worker has no
`auth.uid()` to check against, and doesn't need one, since reaching the function at all already
required the service key.

## FastAPI middleware

```python
# services/orchestrator/credits.py
from fastapi import Depends, HTTPException, Request

async def require_credits(action_key: str):
    async def dependency(request: Request, org_id: str = Depends(get_current_org_id)):
        try:
            new_balance = await db.fetchval(
                "select public.deduct_credits($1, $2)", org_id, action_key
            )
        except InsufficientCreditsError:
            raise HTTPException(
                status_code=402,
                detail={
                    "error": "insufficient_credits",
                    "action": action_key,
                    "message": "Your organization is out of Hunter Credits.",
                },
            )
        request.state.credit_balance = new_balance
        return new_balance
    return dependency

# usage on a route:
@router.post("/scrape/financial-growth")
async def run_financial_growth(
    company_id: str,
    _credits=Depends(require_credits("scrape.financial_growth")),
):
    ...
```

Every route that triggers a scraper or an LLM call takes this dependency, naming its own
`action_key`. A route with no metered cost (reading already-scraped data, listing leads) takes no
credit dependency at all — the middleware is opt-in per route, not a blanket gate.

## What's stubbed vs. real right now

Real and testable today, no Stripe account required: `internal_wallets`, `credit_ledger`,
`credit_costs`, `deduct_credits`/`refund_credits`, the FastAPI middleware, and manually crediting a
wallet for local testing (`insert into credit_ledger ... ; update internal_wallets ...` or a simple
admin seed script).

Stubbed, waiting on a real Stripe account and agreed price points: the `subscription_plans` row
values (name, `monthly_credits`, and `price_id_stripe`), the checkout session creation route, and
the webhook handler. The webhook handler's shape is decided even though it isn't wired:

```python
@router.post("/webhooks/stripe")
async def stripe_webhook(request: Request):
    # TODO once a real Stripe account exists:
    # 1. verify the signature with STRIPE_WEBHOOK_SECRET
    # 2. on checkout.session.completed: look up the org from session.client_reference_id,
    #    look up monthly_credits from subscription_plans by the purchased price, and call
    #    a top-up equivalent to refund_credits() with reason='stripe_topup'
    # 3. on invoice.payment_failed: flag the org (a column/table not yet designed, decide
    #    alongside real pricing, e.g. a grace period vs immediate suspension)
    raise HTTPException(status_code=501, detail="Stripe not yet connected")
```
