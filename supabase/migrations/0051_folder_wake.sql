-- Anfair · priečinky, ktoré sa prebúdzajú
--
-- 0034 built folders as pure grouping: "no rules, no automation, no meaning
-- the user did not put there". That was right about meaning and wrong about
-- what people file for. Watching the library get used, most filing is not
-- "these belong together" but "not now" — and a folder that only hides things
-- is filed into once and then never opened again, because nothing ever brings
-- you back to it.
--
-- A wake date turns filing from hiding into scheduling. "Zavolať v Q4" is not
-- a category, it is a deferral, and the companies in it should come back on
-- their own.
--
-- Deliberately NOT a background job that moves rows out on the day. Waking is
-- read-time: a folder whose wakes_at has arrived simply stops counting as
-- filed, exactly the way lib/queue.ts derives "treba konať" from status and
-- timestamps rather than storing a to-do list that can go stale. Nothing is
-- moved, nothing is removed, and there is no scheduler to fall behind — the
-- rule is recomputed on every read and cannot disagree with itself.
--
-- A date, not a timestamptz: this is a calendar intention ("in October"), not
-- an instant, and nobody defers a phone call to 14:32.

alter table public.lead_folders
  add column wakes_at date;

comment on column public.lead_folders.wakes_at is
  'Optional deferral date. On and after this date the folder is treated as '
  'woken: its companies count as unfiled again and reappear in Nezaradené. '
  'Membership itself is untouched — waking is derived at read time, never a '
  'row that some job has to move.';

-- The library asks "which folders of mine are awake" on every load.
create index lead_folders_wake_idx
  on public.lead_folders (org_id, wakes_at)
  where wakes_at is not null;
