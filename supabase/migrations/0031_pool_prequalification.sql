-- Anfair · pre-qualify the pool, so a hunt selects instead of gambling
--
-- Measured on the live pool: 100 455 companies, 13 719 with a known website,
-- 86 435 confirmed to have none. Both tech_failure and ad_spend are read off a
-- website, so 86% of the pool is structurally incapable of scoring on them --
-- yet selection had no way to tell a company whose site is *visibly failing*
-- from one whose site is fine, and paid 15 credits per company to find out.
-- That is the whole reason a hunt for three returned three weak leads: it was
-- sampling blind and reporting whatever it happened to hit.
--
-- The fix follows the precedent already set by website_prefetch (0028): find
-- out in the background, for the shared pool, unbilled, before anybody asks.
-- One homepage fetch per company yields HTTPS state, footer copyright year,
-- tech stack and inline ad pixels at once -- everything ad_spend needs and two
-- of tech_failure's three clauses -- with no language model and no PageSpeed
-- quota. Selection can then rank by evidence the pool already holds.
--
-- Deliberately a *prior*, not a verdict. The per-lead scrapers still run and
-- still decide the score: mobile Lighthouse needs PageSpeed and is far too
-- slow to run across a pool, and consent-gated or tag-managed sites hide their
-- pixels from any static fetch. So `tech_weak` true is strong evidence while
-- false means "no cheap evidence found", and `ads_uncertain` marks the sites
-- carrying a tag manager whose contents a single fetch cannot see. Ranking may
-- be wrong about a company; scoring never inherits that error.

alter table public.companies
  add column site_signals    jsonb,
  add column site_signals_at timestamptz;

comment on column public.companies.site_signals is
  'Cheap, unbilled homepage evidence used to rank candidates before research: '
  '{https, footer_year, stack, has_ads, ads_uncertain, tech_weak}. A positive '
  'prior only -- false means no cheap evidence, not absence. Written by '
  'app.prequalify; never read as a score (see scoring.py).';

-- The queue this pass walks: companies that have a site and no fresh reading.
create index companies_prequalify_idx
  on public.companies (site_signals_at nulls first)
  where website_url is not null;

-- Ranking reads these out of jsonb on every candidate selection, so the two
-- booleans selection actually sorts on get their own expression indexes.
create index companies_tech_weak_idx
  on public.companies (((site_signals->>'tech_weak')::boolean))
  where site_signals is not null;
create index companies_has_ads_idx
  on public.companies (((site_signals->>'has_ads')::boolean))
  where site_signals is not null;

-- Same cadence as website_prefetch, which feeds it: a company needs a known
-- website before it can be graded.
insert into scheduled_jobs (key, interval_seconds) values
  ('pool_prequalify', 1800)
on conflict (key) do nothing;
