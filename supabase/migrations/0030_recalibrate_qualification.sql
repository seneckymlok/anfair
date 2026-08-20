-- Anfair · make "qualified" mean something
--
-- Two faults, measured against the live book of 224 researched leads, made a
-- hunt for "3 companies" return three companies nobody would call.
--
-- 1. The hunt's bar admitted everything. hunts.check_and_refill counted a lead
--    as qualified when `priority_score > 0 or website_url is not null or
--    financials exist`. Every one of the 224 leads passed that; 8 passed the
--    lens's own threshold. So "3 qualified leads" resolved to "the first 3
--    companies we touched", whatever they scored. Fixed in hunts.py, which now
--    counts priority_flag — set by scoring exactly when score >= the lens
--    threshold — so the hunt's promise and the Lens's definition of a good
--    lead are the same sentence.
--
-- 2. The thresholds sat above what the signals can produce. Web Rescue needed
--    65 from weights of 35/25/25/15: any *two* signals topped out at 60, so
--    three were required. Measured yield: 3.6% of leads reached 65, while 57%
--    scored exactly 25 — one signal. A bar only 3.6% can clear is not a bar,
--    it is a wall, and with the refill cap at 4x requested a hunt would have
--    exhausted long before finding three.
--
-- The weights below are recalibrated on one rule: **two strong signals
-- qualify, one never does.** Each lens keeps a set of strong signals whose any
-- pair clears the threshold, plus supporting signals that sharpen ranking but
-- cannot carry a lead on their own. Expected yield moves from 3.6% to roughly
-- the 21% that already scored 50-60 — reachable inside the refill cap.

-- The shape below is uniform on purpose, so a score stays readable as a number
-- out of 100 and the rule is one sentence: **strong signals are worth 30 each,
-- a supporting signal 10, and the bar is 60 — two strong signals.**
--
-- Key order in these objects carries no meaning: jsonb normalises it (by key
-- length, then alphabetically), so nothing written here survives as an order.
-- Candidate ranking sorts by weight and breaks ties on an explicit list in
-- dispatch._RANKING_TIEBREAK, which is where that decision actually lives.

-- ── Web Rescue (web_agency) ──
-- Strong: tech_failure, financial_growth, recent_award. Supporting: ad_spend.
-- Any two strong = 60 and qualifies; tech_failure + ad_spend = 40 and does not,
-- which is deliberate — ad spend is context for the pitch, never the reason
-- for it. A single signal can never qualify, which is the whole point.
update lenses set
  signal_weights = '{"tech_failure": 30, "financial_growth": 30, "recent_award": 30, "ad_spend": 10}'::jsonb,
  priority_threshold = 60
where persona = 'web_agency' and org_id is null;

-- ── Performance & Growth (performance_marketer) ──
-- Strong: ad_spend, financial_growth, recent_award — this persona sells to
-- companies already spending or holding fresh budget. Supporting: tech_failure.
update lenses set
  signal_weights = '{"ad_spend": 30, "financial_growth": 30, "recent_award": 30, "tech_failure": 10}'::jsonb,
  priority_threshold = 60
where persona = 'performance_marketer' and org_id is null;

-- ── Real Estate Prospecting (b2b_real_estate) ──
-- Only two real signals exist for this lens, so each carries 45 and both are
-- required: 90 qualifies, either one alone (45, or 55 with the floor) does not.
--
-- active_and_incorporated is that floor, not a signal. The registry ingest
-- already keeps only active s.r.o./a.s., so it passes for very nearly every
-- company in the pool. At its old weight of 30 it turned tech_failure alone
-- (45 + 30 = 75 over a 70 bar) into a qualifying lead — precisely the
-- one-signal outcome this migration exists to stop. At 10 it still ranks a
-- verified operating company above an unverified one without ever carrying a
-- lead by itself.
update lenses set
  signal_weights = '{"tech_failure": 45, "no_ad_spend": 45, "active_and_incorporated": 10}'::jsonb,
  priority_threshold = 60
where persona = 'b2b_real_estate' and org_id is null;

-- Existing leads keep the score they were given under the old weights, so
-- their flags no longer agree with their lens. `python -m app.rescore` replays
-- scoring over the book from the stored scrape results (no new scraping, no
-- credits) and is meant to be run once after this migration.
comment on column public.leads.priority_score is
  'Sum of the lens signal weights this lead passed. Qualifying (priority_flag set) at >= lens.priority_threshold, which every system lens calibrates so that two strong signals qualify and one never does. Recompute with python -m app.rescore after changing weights.';
