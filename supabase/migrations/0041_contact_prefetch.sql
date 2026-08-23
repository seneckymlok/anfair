-- Anfair · fetch the recipient before anybody asks for it
--
-- contact_discovery has always run per lead, and only after that lead
-- qualified: dispatch lists it in DEFERRED_UNTIL_QUALIFIED, which was right
-- when the only consumer was a letter being written for one company somebody
-- had already chosen.
--
-- It is wrong for a calling queue. A queue that hands somebody a company with
-- no phone number hands them homework, and the lookup cannot happen while
-- they wait -- two or three page fetches is far too slow to sit in front of.
-- So contacts are gathered in the background, ahead of being needed, exactly
-- as website_prefetch already does for websites.
--
-- `contacts_checked_at` is the queue discipline, and it exists because of a
-- bug this codebase already paid for once: 0038 had to add domain_matched_at
-- after the match pass spent 1 581 consecutive rounds reconsidering the same
-- 5 000 companies, because a company it could not match was left unmarked and
-- so was selected again forever. A company whose site lists no contact at all
-- is the same shape of problem. Marking the attempt is what makes the pass
-- finite.
--
-- Deliberately not a flag: the timestamp says *when*, which is what makes a
-- re-check possible later without re-checking everything. Sites gain a contact
-- page; nothing here assumes the first answer is permanent.
alter table public.companies add column contacts_checked_at timestamptz;

comment on column public.companies.contacts_checked_at is
  'When this company''s website was last read for an email or phone. Null '
  'means never tried. Set whether or not anything was found -- "we looked and '
  'the site prints nothing" is an answer, and without recording it the pass '
  'reconsiders the same companies forever.';

-- The prefetch queue: has a site, nobody has read it for contacts yet.
-- Partial, because a company with no website has no page to read.
create index companies_contact_prefetch_idx
  on public.companies (contacts_checked_at nulls first, created_at)
  where website_url is not null;

-- Same cadence as website_prefetch, which feeds it: a company needs a known
-- website before its pages can be read for an address.
insert into scheduled_jobs (key, interval_seconds) values
  ('contact_prefetch', 1800)
on conflict (key) do nothing;
