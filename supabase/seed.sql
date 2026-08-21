-- Anfair · the minimum a working development database needs
--
-- config.toml has pointed db.seed at this file since the stack was set up,
-- and the file did not exist. That was survivable only because nobody had
-- ever reset: the dev organization, its owner and its wallet were created
-- once through the app's onboarding and then lived in the container. On
-- 2026-08-21 a `supabase db reset` proved what that costs -- the schema came
-- back perfectly and the database was unusable, because every org-scoped
-- test reads `organization_members` and got null.
--
-- So: everything here is state the *app* creates, not state a migration
-- does. Lenses are not here (0003 ships the three global templates), credit
-- costs are not here (0009), and no companies are here -- the pool is
-- sourced, and seeding fake ones would put fixtures in front of real hunts.
--
-- Idempotent throughout, so it is safe to re-run against a live database.

-- ── the pilot login the test suite signs in as ──────────────────────────────
-- These exact credentials, not new ones: tests/test_orchestrate_e2e.py hard-
-- codes pilot@anfair.dev / pilotpass123 and every org-scoped test imports it
-- from there. Local-only by construction -- this file is never applied to a
-- hosted project, and the JWT secret it authenticates against is the
-- well-known development one already in config.toml.
--
-- The empty strings are not decoration. GoTrue scans confirmation_token,
-- recovery_token and the email/phone change columns into Go strings, and a
-- NULL there is not "no token pending" to it -- it is an unscannable value.
-- A user inserted without them looks perfect in psql and answers every
-- sign-in with `500: Database error querying schema`, which reads like the
-- auth container is broken rather than like bad seed data.
insert into auth.users (
  instance_id, id, aud, role, email, encrypted_password,
  email_confirmed_at, created_at, updated_at,
  raw_app_meta_data, raw_user_meta_data,
  confirmation_token, recovery_token,
  email_change, email_change_token_new, email_change_token_current,
  phone_change, phone_change_token, reauthentication_token
) values (
  '00000000-0000-0000-0000-000000000000',
  'd0000000-0000-4000-8000-000000000001',
  'authenticated', 'authenticated', 'pilot@anfair.dev',
  crypt('pilotpass123', gen_salt('bf')),
  now(), now(), now(),
  '{"provider":"email","providers":["email"]}', '{}',
  '', '', '', '', '', '', '', ''
)
on conflict (id) do nothing;

-- The identity row is what makes password login actually resolve; a user
-- without one authenticates against nothing and the app's login page fails
-- in a way that looks like a bad password.
insert into auth.identities (
  provider_id, user_id, identity_data, provider, last_sign_in_at,
  created_at, updated_at
) values (
  'd0000000-0000-4000-8000-000000000001',
  'd0000000-0000-4000-8000-000000000001',
  '{"sub":"d0000000-0000-4000-8000-000000000001","email":"pilot@anfair.dev","email_verified":true}',
  'email', now(), now(), now()
)
on conflict (provider, provider_id) do nothing;

-- ── the organization every org-scoped query hangs off ───────────────────────
-- The on_org_created trigger opens the wallet at zero; the top-up below is
-- separate because it is a development convenience, not part of signup.
insert into public.organizations (id, name, slug, sender_name, sender_role,
                                  agency_name, services_description,
                                  sender_email)
values (
  'a0000000-0000-4000-8000-000000000001',
  'Anfair Pilot', 'anfair-pilot',
  'Vývojár', 'konateľ', 'Anfair Pilot',
  'Tvorba a záchrana webov pre malé a stredné firmy.',
  'pilot@anfair.dev'
)
on conflict (id) do nothing;

insert into public.organization_members (org_id, user_id, role)
values ('a0000000-0000-4000-8000-000000000001',
        'd0000000-0000-4000-8000-000000000001', 'owner')
on conflict (org_id, user_id) do nothing;

-- Enough credits that a test suite which bills real actions does not fail on
-- an empty wallet and read as a scoring bug. Tests that care about balance
-- set their own and restore it afterwards.
update public.internal_wallets
   set balance_credits = 10000
 where org_id = 'a0000000-0000-4000-8000-000000000001'
   and balance_credits < 10000;
