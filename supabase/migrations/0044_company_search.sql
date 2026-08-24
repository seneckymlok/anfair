-- Anfair · find one company by name
--
-- The prompt box answers "who should I be talking to". It cannot answer "what
-- do we have on Tatrabanka", which is the question somebody asks when a name
-- comes up in a meeting or a colleague mentions a firm.
--
-- Unindexed that costs a sequential scan: measured at 139 293 rows, `name
-- ilike '%stavby%'` takes 170ms, and the pool is heading for 375 000 -- so
-- roughly half a second, on every keystroke, by the time the backfill lands.
--
-- Trigrams make the same query an index lookup. And the index is built over a
-- *folded* expression rather than the raw name, because Slovak is typed
-- without diacritics at least as often as with them -- somebody looking for
-- Žilinská stavebná will type "zilinska". The folding is character for
-- character the one migration 0036 established for municipalities and that
-- taxonomy.fold performs in Python, so all three agree by construction.
--
-- An expression index rather than a stored column: `translate(lower(...))` is
-- immutable, so it can back an index directly, and a column would mean
-- another write path through sourcing to keep in step. Same reasoning that
-- rejected unaccent() in 0036, arriving somewhere simpler.
create extension if not exists pg_trgm;

create index companies_name_search_idx on public.companies
  using gin (
    translate(lower(name),
              'áäčďéěíĺľňóôŕřšťúůýž',
              'aacdeeillnoorrstuuyz') gin_trgm_ops
  );

-- IČO is looked up whole, not searched: it is an identifier somebody copies
-- from an invoice, and a partial match on it means nothing.
create index if not exists companies_ico_lookup_idx on public.companies (ico);


-- Search by name or by IČO, in one call.
--
-- Returns what is worth showing in a result row and nothing more; the full
-- picture is a second query for the one company that gets opened. Capped
-- rather than paged, because a search that needs a second page is a search
-- that should be narrowed instead.
create or replace function public.search_companies(p_query text, p_limit int default 12)
returns table (
  id uuid,
  ico text,
  name text,
  municipality text,
  nace_code text,
  website_url text,
  tech_weak boolean,
  has_phone boolean
)
language sql
stable
security definer
set search_path to 'public'
as $$
  with q as (
    select translate(lower(trim(p_query)),
                     'áäčďéěíĺľňóôŕřšťúůýž',
                     'aacdeeillnoorrstuuyz') as folded,
           regexp_replace(trim(p_query), '\s', '', 'g') as digits
  )
  select c.id, c.ico, c.name, c.municipality, c.nace_code, c.website_url,
         (c.site_signals->>'tech_weak')::boolean,
         exists (select 1 from contacts ct
                 where ct.company_id = c.id and ct.kind = 'phone')
    from companies c, q
   where auth.uid() is not null
     and length(q.folded) >= 3
     and (
       c.ico = q.digits
       or translate(lower(c.name),
                    'áäčďéěíĺľňóôŕřšťúůýž',
                    'aacdeeillnoorrstuuyz') like '%' || q.folded || '%'
     )
   -- An exact IČO first, then whoever names themselves most like the query:
   -- similarity puts "Tatra banka" above "Tatrabanka Services" for "tatra
   -- banka" without needing a second query to rank.
   order by (c.ico = q.digits) desc,
            similarity(translate(lower(c.name),
                                 'áäčďéěíĺľňóôŕřšťúůýž',
                                 'aacdeeillnoorrstuuyz'), q.folded) desc,
            c.name
   limit least(p_limit, 25);
$$;

comment on function public.search_companies is
  'Find a company by name (diacritic-insensitive, substring) or by exact ICO. '
  'Three characters minimum -- below that every row matches and the answer is '
  'noise.';


-- Everything already known about one company, in one round trip.
--
-- Shared by two screens that ask the same question from different places: a
-- search result somebody clicked, and the "celá analýza" button on a call
-- card while the phone is ringing. Neither can afford four queries, and the
-- second cannot afford to wait at all.
--
-- Strictly what has already been gathered -- register fields, the site grading
-- prequalify recorded, contacts read off their own pages, tenders they won.
-- Nothing here fetches, scores or charges anything: it is the free half of
-- "analysis", and it is the half that is instant.
create or replace function public.company_dossier(p_company uuid)
returns jsonb
language sql
stable
security definer
set search_path to 'public'
as $$
  select case when auth.uid() is null then null else jsonb_build_object(
    'company', to_jsonb(x) - 'raw',
    'statements', coalesce((c.raw->>'statement_count')::int, 0),
    'contacts', coalesce((
      select jsonb_agg(jsonb_build_object(
               'kind', ct.kind, 'value', ct.value, 'role', ct.role,
               'confidence', ct.confidence, 'source_url', ct.source_url)
             order by ct.kind, ct.confidence)
        from contacts ct where ct.company_id = c.id), '[]'::jsonb),
    'awards', coalesce((
      select jsonb_agg(jsonb_build_object(
               'title', a.title, 'buyer', a.buyer_name,
               'amount', a.amount, 'currency', a.currency,
               'published', a.publication_date, 'url', a.source_url)
             order by a.publication_date desc)
        from procurement_awards a
       where a.country = c.country and a.winner_ico = c.ico), '[]'::jsonb)
  ) end
  from companies c
  cross join lateral (
    select c.id, c.ico, c.name, c.municipality, c.street, c.postal_code,
           c.district, c.region, c.nace_code, c.legal_form, c.established_on,
           c.org_size, c.website_url, c.website_verification, c.site_signals
  ) x
  where c.id = p_company;
$$;

comment on function public.company_dossier is
  'Everything already gathered about one company: register fields, the site '
  'grading, contacts and tenders won. Fetches nothing and charges nothing -- '
  'the instant half of an analysis.';
