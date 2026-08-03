-- Anfair · fill the pool at a useful rate
-- The first production night kept 10 companies. Two things were wrong: the
-- cursor started in the 1991 band (fixed in code), and the job walked 500
-- units once a day, which even at a good yield is under a hundred companies.
--
-- The ingest now batches its writes and fetches twelve at a time, measured at
-- ~36 units a second, so 3 000 units is about 90 seconds of work. Every three
-- hours that is roughly 5 000 companies a day and walks the whole
-- 2024-onward band in about a month.
--
-- Deliberately not faster: RegisterUZ is somebody's public service, and a
-- pool that fills in a week but gets us blocked is worth less than one that
-- fills in a month and keeps working.

update scheduled_jobs set interval_seconds = 10800, updated_at = now()
  where key = 'pool_growth';
