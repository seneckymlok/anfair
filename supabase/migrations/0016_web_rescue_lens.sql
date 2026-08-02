-- Anfair · second system Lens: Web Rescue (web_agency persona)
-- The classifier reads "companies with weak/outdated websites" as a web agency
-- hunting for redesign work — a persona the pilot Lens didn't cover, which
-- 422'd the most natural prompt a web agency would type. Same scraper set as
-- Performance & Growth; the weights invert: the broken website IS the product
-- being sold, ad spend is supporting evidence, financials prove they can pay.

insert into lenses (
  org_id, name, persona, description, region_default, scraper_keys, signal_weights,
  priority_threshold, prompt_template
) values (
  null,
  'Web Rescue',
  'web_agency',
  'Finds solvent companies whose websites are measurably broken or outdated — slow on mobile, no HTTPS, stale content. Built for web agencies selling redesigns and rebuilds.',
  'SK',
  array['registry_lookup', 'financial_growth', 'website_discovery', 'ad_pixel_detect', 'tech_failure_grade'],
  '{"tech_failure": 45, "financial_growth": 35, "ad_spend": 20}'::jsonb,
  65,
  'This lead was flagged because their website has a concrete, measurable technical failure. Lead
with the specific finding from the facts (the exact mobile Lighthouse score, the missing HTTPS, the
stale copyright year) and frame it as a fixable business problem, not an insult. If ad platform
facts are present, note that paid traffic is landing on this broken page. Never claim a problem
that is not in the facts; be specific or drop the point.'
);
