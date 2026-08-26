-- Anfair · analýza, ktorá vždy povie aj to, čo nevie
--
-- Two changes, one intent: the call card's "Celá analýza" should answer the
-- same questions every time it is opened.
--
-- PROFIT (0053) joins revenue. A company can turn over two million and keep
-- nothing, and revenue alone is the wrong number to read out loud: "vidím, že
-- vám rástli tržby" to somebody who has just had a loss-making year is the
-- kind of line that ends a call in the first ten seconds.
--
-- AND `financials` STOPS BEING NULL. It used to collapse to null whenever
-- financial_growth_checked_at was unset, so the whole section vanished from
-- the panel and the reader could not tell "we looked and found nothing" from
-- "we have not looked yet". Those are different facts and the second one is
-- not the company's fault. It is always an object now, carrying `checked`, so
-- the panel can always draw the section and say which of the two it is.
--
-- This is the same principle the scoring already runs on: a missing value is
-- never evidence. Here it is the reading half of it -- a missing value is
-- never silence either.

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
    'financials', jsonb_build_object(
      'checked', c.financial_growth_checked_at is not null,
      'revenue_current_year', c.revenue_current_year,
      'revenue_previous_year', c.revenue_previous_year,
      'revenue_growth_pct', c.revenue_growth_pct,
      'profit_current_year', c.profit_current_year,
      'profit_previous_year', c.profit_previous_year,
      'period', c.revenue_period
    ),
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
  'grading, contacts, tenders won, and revenue and profit where checked. '
  'Fetches nothing and charges nothing -- the instant half of an analysis. '
  'Every key is always present; `financials.checked` distinguishes "looked '
  'and found nothing" from "not looked at yet".';
