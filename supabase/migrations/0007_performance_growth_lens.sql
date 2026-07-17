-- Anfair · seed the pilot Lens
-- See docs/DYNAMIC_LENSES.md for the full signal/threshold rationale. Four scrapers, one system
-- Lens, available to every organization (org_id null) from day one.

insert into scraper_registry (key, name, description, applicable_personas, credit_cost, output_schema) values
  (
    'registry_lookup', 'Registry lookup',
    'ARES (CZ) / RPO (SK) lookup: legal form, status, NACE code, address.',
    array['web_agency','performance_marketer','headhunter','b2b_real_estate','saas_sales','custom']::persona[],
    1,
    '{"type":"object","required":["legal_form","active"],"properties":{
        "legal_form":{"type":"string"},"active":{"type":"boolean"},
        "nace_code":{"type":"string"},"established_on":{"type":"string"}}}'::jsonb
  ),
  (
    'financial_growth', 'Financial growth check',
    'registeruz.sk financial statement pull: last two years of revenue, growth percentage.',
    array['performance_marketer','headhunter','b2b_real_estate','saas_sales']::persona[],
    3,
    '{"type":"object","required":["revenue_previous_year","revenue_current_year","revenue_growth_pct"],"properties":{
        "revenue_previous_year":{"type":"number"},"revenue_current_year":{"type":"number"},
        "revenue_growth_pct":{"type":"number"}}}'::jsonb
  ),
  (
    'ad_pixel_detect', 'Ad pixel detection',
    'Scans the homepage HTML already fetched by tech_failure_grade for a Google Ads conversion tag or a Meta Pixel.',
    array['performance_marketer']::persona[],
    2,
    '{"type":"object","required":["ad_platforms_detected"],"properties":{
        "ad_platforms_detected":{"type":"array","items":{"type":"string"}},
        "google_ads_conversion_id":{"type":["string","null"]},
        "meta_pixel_id":{"type":["string","null"]}}}'::jsonb
  ),
  (
    'tech_failure_grade', 'Technical failure grading',
    'Mobile Lighthouse performance score, HTTPS presence, tech stack fingerprint age, footer copyright year.',
    array['web_agency','performance_marketer']::persona[],
    5,
    '{"type":"object","required":["mobile_lighthouse_score","https_enabled"],"properties":{
        "mobile_lighthouse_score":{"type":"number"},"https_enabled":{"type":"boolean"},
        "footer_copyright_year":{"type":["number","null"]},"tech_stack":{"type":"array","items":{"type":"string"}}}}'::jsonb
  );

insert into lenses (
  org_id, name, persona, description, region_default, scraper_keys, signal_weights,
  priority_threshold, prompt_template
) values (
  null,
  'Performance & Growth',
  'performance_marketer',
  'Finds financially healthy, growing companies that are actively paying for ads while sending that traffic to a technically broken landing page. Built for performance/PPC agencies buying leads.',
  'SK',
  array['registry_lookup', 'financial_growth', 'ad_pixel_detect', 'tech_failure_grade'],
  '{"financial_growth": 40, "ad_spend": 35, "tech_failure": 25}'::jsonb,
  70,
  'This lead was flagged because they are actively paying for ads while their landing page has a
concrete technical failure. Name the specific ad platform detected (Google Ads or Meta) and, if a
mobile Lighthouse score or an HTTPS/tech-stack finding is present in the facts, reference the exact
number. Do not write a vague "your site could be faster"; be specific or say nothing about it.'
);
