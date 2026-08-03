-- Anfair · who to actually write to
-- The chain ran from a registry walk all the way to a signed Slovak letter
-- and stopped one inch short: nothing in the system knew a single email
-- address. Every lead required the user to go find a recipient by hand, which
-- is the whole job the product claims to remove.
--
-- Two sources, both public. Websites carry addresses and phone numbers,
-- usually on a contact page. RPO carries statutory representatives by name,
-- which is what turns "Dobrý deň," into "Dobrý deň, pán Novák".
--
-- Deliberately NOT stored: RPO returns each representative's home address.
-- That is personal data we have no purpose for, and holding it because it
-- happened to be in the response is exactly the reasoning GDPR exists to
-- prevent. Name and role only.

create table public.contacts (
  id           uuid primary key default gen_random_uuid(),
  company_id   uuid not null references public.companies(id) on delete cascade,
  -- email | phone | person
  kind         text not null check (kind in ('email', 'phone', 'person')),
  -- The address, the number, or the person's name.
  value        text not null,
  -- 'konateľ', 'člen predstavenstva' for people; 'info', 'obchod' for inboxes.
  role         text,
  -- 'website' | 'rpo'; paired with source_url this is the provenance record
  -- that says why we hold this and where it came from.
  source_kind  text not null check (source_kind in ('website', 'rpo')),
  source_url   text,
  -- high  = named contact page or the official register
  -- medium = elsewhere on the company's own site
  -- low    = pattern-derived, unconfirmed
  confidence   text not null default 'medium'
                 check (confidence in ('high', 'medium', 'low')),
  created_at   timestamptz not null default now(),
  updated_at   timestamptz not null default now(),
  unique (company_id, kind, value)
);

create index contacts_company_idx on public.contacts (company_id, kind);

alter table public.contacts enable row level security;
-- Same visibility as companies: public-record and public-website data, read by
-- any signed-in user, written only by the service role.
create policy contacts_read on public.contacts for select
  using (auth.uid() is not null);
grant select on public.contacts to authenticated;

insert into credit_costs (action_key, credits, description) values
  ('scrape.contact_discovery', 2,
   'Hľadanie e-mailov a telefónov na webe firmy')
on conflict (action_key) do nothing;
