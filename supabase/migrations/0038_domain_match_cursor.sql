-- Anfair · the match pass needs to remember it tried
--
-- 0037 gave companies a `website_candidate`, and the matching pass selected
-- the ones that had none yet. That works exactly once. A company the index
-- cannot match keeps a null candidate, so the next pass selects it again --
-- and the pass after that, forever. Measured on the first full run: 1 581
-- consecutive passes reconsidered the same 5 000 companies and proposed
-- nothing, while 370 000 companies behind them were never looked at once.
--
-- Not a candidate column and not website_checked_at. "We offered the index to
-- this company" is a different fact from "we fetched a page and learned
-- whether it is theirs": the first is free and repeatable, the second costs a
-- request and is a finding. Conflating them would have let a failed match
-- mark a company as having no website, which is exactly the confusion that
-- made 50 994 companies invisible to discovery earlier.
--
-- Nullable and never backfilled: a null means "never offered", which is the
-- honest state for every row that existed before this migration, and the
-- first pass after it will offer them.
alter table public.companies add column domain_matched_at timestamptz;

comment on column public.companies.domain_matched_at is
  'When the SK-NIC index was last offered to this company, matched or not. '
  'The match pass''s queue discipline -- null means never offered. Distinct '
  'from website_checked_at, which records that a page was actually fetched.';

-- The match queue: never-offered first, oldest in the pool first within that.
-- Partial, because a company that already has a website is not a question the
-- index is asked to answer.
create index companies_domain_match_idx
  on public.companies (domain_matched_at nulls first, created_at)
  where website_url is null;
