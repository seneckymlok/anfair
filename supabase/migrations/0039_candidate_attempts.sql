-- Anfair · an unreachable candidate must eventually be given up on
--
-- 0037 made verification honest about not knowing: a page that could not be
-- read proves nothing, so the candidate is kept and only its queue position
-- moves. That is right, and incomplete. With no count of how many times a
-- candidate has been unreachable, "try again later" means "try again
-- forever" -- the pass never empties, and the dead hosts are re-fetched on
-- every lap.
--
-- Measured on the live run: 43% of candidates are unreachable, so roughly
-- 46 000 of 111 154 would have cycled indefinitely.
--
-- Three attempts, then settled. That keeps a site down for an afternoon from
-- being written off on one bad minute, while making the queue finite. A
-- candidate given up on is cleared and website_checked_at is stamped -- "no
-- verifiable website", which is what website_discovery has always called this
-- state, and which is honest: three attempts across separate passes found
-- nothing to read.
alter table public.companies
  add column website_candidate_attempts smallint not null default 0;

comment on column public.companies.website_candidate_attempts is
  'How many times verification has failed to *read* this candidate''s page. '
  'Not failures to prove ownership -- those settle immediately. At 3 the '
  'candidate is given up on, so the queue is finite.';
