-- Anfair · notes people can actually keep
--
-- Two things were already here and unreachable from the interface:
-- leads.notes (a text column nothing has ever written) and lead_events (an
-- append-only log carrying note, actor and timestamp for every status
-- transition, written by updateLeadStatus and read by nothing at all).
--
-- The library needs both, for different jobs. leads.notes becomes the *pinned*
-- note: the one fact about a company you must see before speaking to them,
-- editable in place. lead_events stays the history: dated, attributed, and
-- impossible to overwrite, which is what makes it worth trusting a month later.
--
-- The only schema change either needs: lead_events.to_status was NOT NULL,
-- so a note could only be recorded as a side-effect of moving a lead's status.
-- That forced a lie -- "I called them and they said call back in a month" is a
-- note about a lead whose status has not changed. to_status is now nullable,
-- and the check keeps every row meaningful: an event is a status change, a
-- note, or both, never empty.
alter table public.lead_events alter column to_status drop not null;

alter table public.lead_events
  add constraint lead_events_says_something
  check (to_status is not null or note is not null);

comment on table public.lead_events is
  'Append-only activity log per lead: status transitions, notes, or both. '
  'to_status null means a note with no status change. Never updated or '
  'deleted -- the pinned summary lives on leads.notes instead, precisely so '
  'that editing it cannot rewrite this history.';

comment on column public.leads.notes is
  'The pinned note shown at the top of a lead in the library: the one thing '
  'to remember before contacting them. Overwritable on purpose; the durable '
  'record of what was known when lives in lead_events.';
