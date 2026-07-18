-- Anfair · pricing tiers (user-locked 2026-07-18)
-- Starter €149/mo -> 2,000 credits; Pro €299/mo -> 5,000 credits. Starter is deliberately
-- shaped to a worse per-credit price (€0.075 vs €0.06) so Pro is the obvious real plan.
-- price_id_stripe stays null until Stripe goes live (docs/BILLING.md stub); the price in EUR
-- lives here so the web app can render tiers without hardcoding money in the frontend.

alter table public.subscription_plans
  add column price_eur_month int not null default 0;

-- RLS, the plans_read policy, and the authenticated SELECT grant already exist from 0005.
insert into subscription_plans (name, monthly_credits, price_eur_month) values
  ('Starter', 2000, 149),
  ('Pro',     5000, 299);
