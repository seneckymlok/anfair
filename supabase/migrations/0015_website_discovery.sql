-- Anfair · website discovery
-- The registry pool knows IČO + name but no website, which locks the two web
-- scrapers (ad_pixel_detect, tech_failure_grade) out of every auto-selected
-- target. website_discovery finds a company's site and — critically — verifies
-- it (IČO or normalized-name match on the fetched pages) before anything
-- downstream may treat it as a fact.

alter table public.companies
  add column website_url          text,
  -- 'ico_match' (strong: the company's IČO appears on the site),
  -- 'name_match' (weaker: normalized name found, parked-page patterns absent),
  -- null when discovery ran and found nothing verifiable.
  add column website_verification text
    check (website_verification in ('ico_match', 'name_match')),
  add column website_checked_at   timestamptz;

insert into scraper_registry (key, name, description, applicable_personas, credit_cost, output_schema) values
  (
    'website_discovery', 'Website discovery',
    'Finds and verifies a company''s website from its legal name and IČO: candidate domains are guessed (heuristics + LLM proposal), then each is fetched and must carry the IČO or the company name before it counts. A null result means "no verifiable website", never a guess.',
    array['web_agency','performance_marketer','headhunter','b2b_real_estate','saas_sales','custom']::persona[],
    2,
    '{"type":"object","required":["website_url","verification"],"properties":{
        "website_url":{"type":["string","null"]},
        "verification":{"type":["string","null"],"enum":["ico_match","name_match",null]},
        "candidates_checked":{"type":"array","items":{"type":"string"}}}}'::jsonb
  );

insert into credit_costs (action_key, credits, description) values
  ('scrape.website_discovery', 2, 'Find and verify a company''s website from its name and IČO');

-- The pilot Lens gains the discovery step. Order documents intent (discovery
-- before the web scrapers it feeds), though dispatch handles each key on its
-- own terms.
update lenses
  set scraper_keys = array[
    'registry_lookup', 'financial_growth', 'website_discovery',
    'ad_pixel_detect', 'tech_failure_grade'
  ]
  where org_id is null and name = 'Performance & Growth';
