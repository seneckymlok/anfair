-- Anfair · warm the pool with websites
-- The pool grew to thousands of companies while 13 of them had a known
-- website, because discovery only ran during a hunt. A company with no
-- website is a thin lead, so the pool was large and hollow.
--
-- The background pass runs without a language model (heuristics only, so it
-- cannot eat the free tier's daily quota) and works in priority order: tender
-- winners first, then companies with filed statements. Measured against
-- winners it finds 36% of sites at ~58 companies a minute, against ~0% at the
-- alphabetical head of the pool, which is why the ordering matters more than
-- the batch size.

insert into scheduled_jobs (key, interval_seconds) values
  ('website_prefetch', 1800)
on conflict (key) do nothing;
