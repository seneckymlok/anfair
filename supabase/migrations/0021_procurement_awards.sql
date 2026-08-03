-- Anfair · public procurement awards as a buying signal
-- The registries told us what a company IS. This tells us what just HAPPENED
-- to it. A company that won a public contract last week has budget, a
-- deadline, and a reason to care how it looks; that is a far better moment to
-- write to them than any static attribute.
--
-- Note the direction. Every existing tender platform in this region serves
-- companies that want to WIN contracts. This table is the same data read the
-- other way: who just won, and is therefore worth selling to.
--
-- Source is TED (api.ted.europa.eu), which publishes contract award notices
-- for the whole EU and, crucially, carries the winner's national registration
-- number. That is the same key companies is unique on, so an award joins to a
-- company row exactly, with no name matching anywhere.

create table public.procurement_awards (
  id               uuid primary key default gen_random_uuid(),
  -- TED publication number, e.g. '370961-2026'.
  notice_number    text not null,
  country          text not null check (country in ('SK', 'CZ')),
  -- The winner. Deliberately not a foreign key: a company can win a contract
  -- before it exists in our pool, and that award is precisely the reason to
  -- add it. Joined on (country, ico) when a company row does exist.
  winner_ico       text not null,
  winner_name      text,
  buyer_name       text,
  title            text,
  amount           numeric(16, 2),
  currency         text,
  publication_date date not null,
  source_url       text not null,
  raw              jsonb not null default '{}',
  created_at       timestamptz not null default now(),
  -- One notice can award to several winners; each is its own signal.
  unique (notice_number, winner_ico)
);

-- The lookup every lead does: "has this company won anything lately?"
create index procurement_awards_winner_idx
  on public.procurement_awards (country, winner_ico, publication_date desc);
create index procurement_awards_date_idx
  on public.procurement_awards (publication_date desc);

alter table public.procurement_awards enable row level security;
-- Public-record data, same visibility rule as companies: any signed-in user
-- may read it, only the service role writes.
create policy procurement_awards_read on public.procurement_awards for select
  using (auth.uid() is not null);
grant select on public.procurement_awards to authenticated;

insert into credit_costs (action_key, credits, description) values
  ('scrape.procurement_check', 1,
   'Kontrola verejných zákaziek vyhratých firmou za posledné mesiace')
on conflict (action_key) do nothing;
