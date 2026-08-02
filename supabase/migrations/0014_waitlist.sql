-- Anfair · public waitlist
-- Pre-launch email capture for the marketing landing page. Unlike every other
-- table in this schema, inserts here are PUBLIC: an anonymous visitor (the anon
-- role, no auth cookie) must be able to add a row. Reads stay closed — there is
-- no SELECT policy, so no one reads the list through the API; only the service
-- role (which bypasses RLS) can export it.

create table public.waitlist (
  id          uuid primary key default gen_random_uuid(),
  email       text not null,
  role        text,                 -- optional: what the signup does (self-described)
  referrer    text,                 -- HTTP referer at submit time, for attribution
  user_agent  text,
  created_at  timestamptz not null default now()
);

-- One signup per address. Case-insensitive so Foo@x.com and foo@x.com collide;
-- the server action treats a collision as success ("already on the list").
create unique index waitlist_email_key on public.waitlist (lower(email));

alter table public.waitlist enable row level security;

-- Default privileges in 0001 only grant DML to authenticated + service_role, so
-- anon needs an explicit insert grant. No select grant to anon on purpose.
grant insert on public.waitlist to anon, authenticated;

create policy waitlist_insert on public.waitlist for insert
  to anon, authenticated
  with check (true);
