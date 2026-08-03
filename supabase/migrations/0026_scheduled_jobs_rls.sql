-- Anfair · close the last open table
-- scheduled_jobs is touched only by the scheduler, which connects with
-- service-level access and bypasses RLS anyway. No grant was ever made to
-- `authenticated`, so it is not reachable through the API today, but that is
-- a fact about a missing grant rather than a stated rule.
--
-- Enabled with no policy at all, which denies every non-service role. The
-- distinction matters: a table that is closed because someone forgot to open
-- it is one migration away from an accident, while a table that is closed on
-- purpose stays closed.

alter table public.scheduled_jobs enable row level security;
