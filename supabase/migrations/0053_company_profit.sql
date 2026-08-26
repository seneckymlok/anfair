-- Anfair · zisk: the number a caller actually asks about
--
-- 0049 added revenue and its year-over-year growth, because growth is what the
-- lens scores. Revenue is the wrong number to read out loud on a call though:
-- a company can turn over two million and keep nothing, and "vidím, že vám
-- rástli tržby" to somebody who just had a loss-making year lands badly.
--
-- Profit comes from the same income statement financial_growth already fetches
-- and parses, on the same request, so this costs no extra call to registeruz.
-- It is the "výsledok hospodárenia za účtovné obdobie po zdanení" line, matched
-- by its own label rather than by row number: numbering moves between
-- templates, and reading the wrong line would put a false figure in front of
-- somebody who is about to ring the company.
--
-- Stored as filed, never annualised. Revenue is annualised so two periods of
-- different length can be compared for growth; profit is not being compared to
-- anything here, and scaling a part-year loss by 12/months would invent a
-- figure nobody filed.
--
-- Nullable with no backfill of its own: every company whose statements have
-- already been read keeps its revenue and simply has no profit until the next
-- pass revisits it. Resetting financial_growth_checked_at to force that would
-- re-walk every filer in the pool, and the queue would rather hand out a
-- company with a known turnover than wait.

alter table public.companies
  add column profit_current_year  numeric,
  add column profit_previous_year numeric;

comment on column public.companies.profit_current_year is
  'Net profit after tax for the latest ordinary filing, exactly as filed '
  '(never annualised). Null means the filing had no such row, or the company '
  'has not been re-read since this column existed.';
