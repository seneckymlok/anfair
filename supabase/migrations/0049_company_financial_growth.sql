-- Anfair · tržby v dossieri, nielen v knižnici
--
-- The dossier on the call card already answers "is this company alive"
-- (last_statement_period, 0047) and "did the state pay them" (awards). It did
-- not answer "are they growing", which is the one number knižnica shows for a
-- lead and the call card could not -- because revenue was only ever fetched
-- per lead (scrape_jobs.lead_id), and a company in the call queue has no lead
-- yet by construction (next_call excludes companies that already have one).
--
-- Same fix as vitality: read it straight onto companies, company-keyed,
-- outside scrape_jobs/credits entirely. Revenue is a fact about the company,
-- not a billable per-org action, so the credit machinery scrape_jobs carries
-- does not apply here any more than it did for the filing-period check.
alter table public.companies
  add column revenue_current_year numeric,
  add column revenue_previous_year numeric,
  add column revenue_growth_pct numeric,
  add column revenue_period text,
  add column financial_growth_checked_at timestamptz;

comment on column public.companies.revenue_growth_pct is
  'Year-over-year revenue growth from RegisterUZ, annualized. Null after a '
  'check means either PDF-only filings (nothing structured to read) or no '
  'prior-period figure to compare against -- both a checked, honest miss.';

comment on column public.companies.financial_growth_checked_at is
  'When revenue was last read from RegisterUZ. Stamped whether or not a '
  'figure was found, so the pass advances instead of re-reading the same '
  'rows.';

-- Only worth spending a multi-request RegisterUZ read on companies that are
-- both callable and not already known to be dormant -- revenue on a shell
-- that stopped filing in 2016 answers nothing anybody acts on.
create index companies_financial_growth_idx
  on public.companies (financial_growth_checked_at nulls first, created_at)
  where website_url is not null;

insert into scheduled_jobs (key, interval_seconds) values
  ('financial_growth_check', 3600)
on conflict (key) do nothing;

-- Surface it in the dossier both screens share (call card's "celá analýza"
-- and the company search result) -- the same instant, free half of analysis
-- company_dossier already promises, just one more fact it already has.
create or replace function public.company_dossier(p_company uuid)
returns jsonb
language sql
stable
security definer
set search_path to 'public'
as $$
  select case when auth.uid() is null then null else jsonb_build_object(
    'company', to_jsonb(x) - 'raw',
    'statements', coalesce((c.raw->>'statement_count')::int, 0),
    'financials', case when c.financial_growth_checked_at is null then null
      else jsonb_build_object(
        'revenue_current_year', c.revenue_current_year,
        'revenue_previous_year', c.revenue_previous_year,
        'revenue_growth_pct', c.revenue_growth_pct,
        'period', c.revenue_period
      )
    end,
    'contacts', coalesce((
      select jsonb_agg(jsonb_build_object(
               'kind', ct.kind, 'value', ct.value, 'role', ct.role,
               'confidence', ct.confidence, 'source_url', ct.source_url)
             order by ct.kind, ct.confidence)
        from contacts ct where ct.company_id = c.id), '[]'::jsonb),
    'awards', coalesce((
      select jsonb_agg(jsonb_build_object(
               'title', a.title, 'buyer', a.buyer_name,
               'amount', a.amount, 'currency', a.currency,
               'published', a.publication_date, 'url', a.source_url)
             order by a.publication_date desc)
        from procurement_awards a
       where a.country = c.country and a.winner_ico = c.ico), '[]'::jsonb)
  ) end
  from companies c
  cross join lateral (
    select c.id, c.ico, c.name, c.municipality, c.street, c.postal_code,
           c.district, c.region, c.nace_code, c.legal_form, c.established_on,
           c.org_size, c.website_url, c.website_verification, c.site_signals
  ) x
  where c.id = p_company;
$$;

comment on function public.company_dossier is
  'Everything already gathered about one company: register fields, the site '
  'grading, contacts, tenders won and revenue growth where checked. Fetches '
  'nothing and charges nothing -- the instant half of an analysis.';
