-- Anfair · third system Lens: Real Estate Prospecting (b2b_real_estate persona)
-- Internal use: our own agency prospecting realitné agentúry/kanceláre (s.r.o./a.s., SK+CZ)
-- to sell a website rebuild and/or Google/Meta Ads management. persona 'b2b_real_estate'
-- already exists in the enum and the Orchestrator Agent already routes property prompts to
-- it (agent.py), but no Lens used it yet, so that prompt 422'd with no_lens_for_persona.
--
-- Unlike Performance & Growth / Web Rescue, this is a static fit profile with no timing
-- trigger (no tender win, no fresh ad campaign) — the reasoning behind the weights below
-- is documented in scoring.py next to the two new evaluators.
--
-- financial_growth stays in the scraper set (it's free to include: dispatch.py already
-- skips it cleanly for CZ targets) but is deliberately NOT scored here. Two reasons: it's
-- SK-only (registeruz.sk has no CZ equivalent), so weighting it would structurally zero
-- out every CZ lead regardless of merit; and the target profile only asks for "financially
-- real, operating", not "growing" — growth is not the qualifying question for this persona.

insert into lenses (
  org_id, name, persona, description, region_default, scraper_keys, signal_weights,
  priority_threshold, prompt_template
) values (
  null,
  'Real Estate Prospecting',
  'b2b_real_estate',
  'Finds active, correctly-incorporated real estate agencies (s.r.o./a.s.) with a measurably
weak website and no active paid advertising — a static fit profile for selling a website
rebuild and/or Google/Meta Ads management, not a timing-triggered lens.',
  'SK',
  array['registry_lookup', 'financial_growth', 'website_discovery', 'ad_pixel_detect', 'tech_failure_grade', 'contact_discovery'],
  '{"tech_failure": 45, "active_and_incorporated": 30, "no_ad_spend": 25}'::jsonb,
  70,
  'This lead was flagged because their website has a concrete, measurable technical failure
and they show no sign of running paid Google or Meta ads. Name the specific finding from the
facts (the exact mobile Lighthouse score, the missing HTTPS, the stale copyright year) and
frame the pitch around both angles this agency could plausibly buy: a rebuilt website, and
a first paid-acquisition campaign since they are not running one today. Never claim a
platform is absent unless the facts confirm the ad-pixel scan ran and found nothing; never
claim ad spend that was not detected. Be specific about the technical finding or drop it.'
);

-- Document the new evaluators these weights depend on (scoring.py registers them under
-- these exact keys). Not a new scraper_registry row for either — see scoring.py comments.
