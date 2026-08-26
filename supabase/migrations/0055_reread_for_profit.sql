-- Anfair · prečítať znova tie závierky, ktoré sme čítali pred ziskom
--
-- 0053 added profit; every company whose statements were read before that is
-- now sitting on a revenue figure and a null profit. The dossier cannot tell
-- that apart from "we read the filing and it had no such row", so it would
-- report "závierka ho neuvádza" about companies whose filing was never asked
-- the question. Small lie, exactly the kind this product exists not to tell.
--
-- Clearing the stamp puts them back in revenue.py's candidate queue, which
-- re-reads them at 60 a run and fills both numbers from one request. Only
-- companies with a phone are candidates in the first place, so this re-walks
-- the callable slice rather than the pool: ~1 300 rows, not 375 000.
--
-- The revenue figures are deliberately left in place while they wait. A stale
-- turnover is still the turnover, and blanking it would take numbers off the
-- call cards for as long as the re-read takes.

update public.companies
   set financial_growth_checked_at = null
 where financial_growth_checked_at is not null
   and profit_current_year is null;
