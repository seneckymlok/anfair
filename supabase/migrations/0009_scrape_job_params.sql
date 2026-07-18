-- Anfair · scrape_jobs.params
-- 0006 gave jobs an output (result jsonb) but no input. Scrapers need one: ad_pixel_detect takes
-- the website URL to scan, registry_lookup takes {country, ico}. The dispatcher fills params when
-- it enqueues; workers read it and nothing else, so a job row is self-contained and replayable.

alter table public.scrape_jobs
  add column params jsonb not null default '{}';
