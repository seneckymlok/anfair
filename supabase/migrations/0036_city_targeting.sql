-- Anfair · target a town, not just a region
--
-- 0035 started persisting `mesto`, which the ingest had been fetching and
-- discarding since the beginning. This makes it filterable.
--
-- The obvious version does not work. The register does not answer a city
-- name: it answers "Bratislava - mestská časť Nové Mesto", "Košice - mestská
-- časť Sever". So `municipality = 'Bratislava'` matches nothing at all, and
-- an equality index over the column -- which is what the obvious version
-- would build -- indexes the wrong question. Seventeen distinct strings begin
-- with Bratislava, and a person typing it means all of them.
--
-- Add to that: prompts arrive without diacritics ("zilina", "kosice",
-- "presov") about as often as with them.
--
-- So the match is a prefix match over a folded copy. `municipality_folded` is
-- written by app.sourcing using taxonomy.fold -- the *same function* that
-- folds the prompt in app.clarify, which is the only way the two ends are
-- guaranteed to agree. A text_pattern_ops index makes `like 'bratislav%'` an
-- index range scan rather than a sequential read of the pool.
--
-- unaccent() would have done the folding in the database and was rejected
-- twice over: it is an extension this project does not otherwise need, and it
-- is not IMMUTABLE, so it cannot back an index or a generated column without
-- a wrapper. translate() below is immutable and needs nothing installed.

alter table public.companies add column municipality_folded text;

comment on column public.companies.municipality_folded is
  'municipality, lowercased and stripped of diacritics, for prefix matching '
  'against a folded prompt. Written by app.sourcing via taxonomy.fold; the '
  'backfill below reproduces that folding in SQL. Never displayed -- '
  'municipality is what a person reads.';

-- The one-time backfill for rows already in the pool. Every row the ingest
-- touches after this gets the Python folding instead; the two must agree, and
-- tests/test_sourcing.py asserts they do over both alphabets.
--
-- The character list is Slovak plus the Czech letters the register carries
-- for CZ-registered names (ě ř ů). It is exactly the set that Python's
-- NFD-decompose-and-drop-combining-marks removes, which is what makes the two
-- foldings equivalent rather than merely similar.
update public.companies
   set municipality_folded =
         translate(lower(municipality),
                   'áäčďéěíĺľňóôŕřšťúůýž',
                   'aacdeeillnoorrstuuyz')
 where municipality is not null;

-- text_pattern_ops, not the default: a btree built with the database's
-- collation cannot serve `like 'prefix%'`, so the default operator class
-- would create an index the city filter never uses.
create index companies_city_prefix_idx
  on public.companies (municipality_folded text_pattern_ops);
