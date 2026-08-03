-- Anfair · a won contract becomes a scored signal
-- The three original signals all describe a condition that was already true
-- last month. recent_award is the first one that describes an event, and the
-- weights say so: timing is worth more than any single condition, because a
-- company with fresh budget and a live deadline is reachable in a way the
-- same company was not in March.
--
-- Both lenses keep summing to 100 so the score stays readable as a
-- percentage, and both keep their thresholds. The practical effect is that a
-- tender winner with one real weakness now clears the bar, which is exactly
-- the lead an agency should see first.

update lenses set signal_weights = '{
  "recent_award": 25,
  "financial_growth": 30,
  "ad_spend": 25,
  "tech_failure": 20
}'::jsonb
where org_id is null and name = 'Performance & Growth';

update lenses set signal_weights = '{
  "recent_award": 25,
  "tech_failure": 35,
  "financial_growth": 25,
  "ad_spend": 15
}'::jsonb
where org_id is null and name = 'Web Rescue';
