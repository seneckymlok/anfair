"""Lead scoring: turn a lead's finished scrape jobs into priority_score/flag.

Implements the scoring table in docs/DYNAMIC_LENSES.md exactly:

  financial_growth (weight 40): registry says active + legal form s.r.o./a.s.,
      and revenue growth >= 15% YoY. One addition the spec's "last two filed
      statements" wording implies but live data made explicit (a filer whose
      newest statement was 2015 must not count as "growing"): the statement
      period must end within the last 24 months.
  ad_spend (weight 35): ad_pixel_detect found at least one platform.
  tech_failure (weight 25): mobile Lighthouse < 50, or no HTTPS, or footer
      copyright year more than 2 years stale. (The doc also lists "tech stack
      fingerprint older than 3 years"; stack entries carry no reliable version
      dates yet, so that clause contributes nothing until they do.)
  ux_failure (weight 10, added 0032): accessibility score below 70, sourced
      from the same PSI call as tech_failure. Deliberately supporting rather
      than strong: it shares tech_failure's literal source (one Lighthouse
      run), so weighting it as a second independent signal would let one
      website-quality fact count twice toward the bar. At 10 it sharpens
      ranking and shows as its own citable finding without ever qualifying a
      lead alone or paired only with tech_failure (10 + 30/45 always < 60).

score = sum of weights of passed signals; score >= lens.priority_threshold
sets priority_flag = 'HIGH_PRIORITY_WASTE' (the Lens's flag), else null.

A signal whose scraper produced no succeeded result simply does not pass —
missing data never counts as evidence.

Two more evaluators, added for the Real Estate Prospecting lens (0029), which
has no timing trigger and needs signals that work identically for SK and CZ:

  active_and_incorporated: registry_lookup active + legal form only, no
      growth requirement. financial_growth is SK-only (registeruz.sk has no
      CZ equivalent), so it stays a separate, non-scored fact for this lens
      rather than a signal — weighting it would zero out every CZ lead.
  no_ad_spend: the inverse of ad_spend, reading the same ad_pixel_detect
      result rather than a second scraper. Only passes when the scrape
      actually succeeded and found nothing — a failed/unreachable fetch is
      no evidence either way, not a pass.
"""

import logging
from datetime import date

from .db import get_pool

log = logging.getLogger("anfair.scoring")

FINANCIAL_FRESHNESS_MONTHS = 24
GROWTH_THRESHOLD_PCT = 15.0
LIGHTHOUSE_FAIL_BELOW = 50
ACCESSIBILITY_FAIL_BELOW = 70
COPYRIGHT_STALE_YEARS = 2

# Legal forms that pass the shell-company filter. SK registries return the
# long-form Slovak name; CZ ARES returns a numeric code (112 = s.r.o., 121 = a.s.).
_SK_FORMS = ("ručením obmedzeným", "akciová spoločnosť")
_CZ_FORM_CODES = {"112", "121"}


def _acceptable_legal_form(legal_form: str) -> bool:
    lowered = legal_form.lower()
    return (
        any(marker in lowered for marker in _SK_FORMS)
        or legal_form.strip() in _CZ_FORM_CODES
        or "s.r.o" in lowered
        or "a.s." in lowered
    )


def _fresh_enough(period: str | None) -> bool:
    """period is the scraper's 'YYYY-MM..YYYY-MM' extra; unknown = not fresh."""
    if not period or ".." not in period:
        return False
    try:
        year, month = map(int, period.split("..")[1].split("-"))
    except ValueError:
        return False
    today = date.today()
    age_months = (today.year - year) * 12 + (today.month - month)
    return age_months <= FINANCIAL_FRESHNESS_MONTHS


def _financial_growth_passed(results: dict[str, dict]) -> bool:
    registry = results.get("registry_lookup")
    financial = results.get("financial_growth")
    if not registry or not financial:
        return False
    return (
        bool(registry.get("active"))
        and _acceptable_legal_form(str(registry.get("legal_form", "")))
        and float(financial.get("revenue_growth_pct", 0)) >= GROWTH_THRESHOLD_PCT
        and _fresh_enough(financial.get("period"))
    )


def _ad_spend_passed(results: dict[str, dict]) -> bool:
    detected = (results.get("ad_pixel_detect") or {}).get("ad_platforms_detected")
    return bool(detected)


def _tech_failure_passed(results: dict[str, dict]) -> bool:
    tech = results.get("tech_failure_grade")
    if not tech:
        return False
    score = tech.get("mobile_lighthouse_score")
    if score is not None and score < LIGHTHOUSE_FAIL_BELOW:
        return True
    if tech.get("https_enabled") is False:
        return True
    year = tech.get("footer_copyright_year")
    if year is not None and date.today().year - int(year) > COPYRIGHT_STALE_YEARS:
        return True
    return False


def _ux_failure_passed(results: dict[str, dict]) -> bool:
    """Accessibility, not performance: a site can load fast and still fail its
    visitors (unreadable contrast, unlabeled buttons and links, a console full
    of errors). Reads the same tech_failure_grade result rather than a second
    scraper -- one PSI call already returns every Lighthouse category
    requested, and this is a real category from that same run, not a guess."""
    tech = results.get("tech_failure_grade")
    if not tech:
        return False
    score = tech.get("accessibility_score")
    return score is not None and score < ACCESSIBILITY_FAIL_BELOW


def _active_and_incorporated_passed(results: dict[str, dict]) -> bool:
    """The 'financially real, operating business' floor, decoupled from
    revenue growth so it works identically for SK and CZ: financial_growth
    is SK-only (registeruz.sk has no CZ equivalent), so bundling growth into
    this check would zero out every CZ lead by construction, not by merit.
    Reads registry_lookup only, which both RPO and ARES already provide."""
    registry = results.get("registry_lookup")
    if not registry:
        return False
    return bool(registry.get("active")) and _acceptable_legal_form(
        str(registry.get("legal_form", ""))
    )


def _no_ad_spend_passed(results: dict[str, dict]) -> bool:
    """The inverse of ad_spend, reusing ad_pixel_detect's own result rather
    than a second scraper: the Performance & Growth lens wants ads found,
    this lens wants ads absent. The one thing that must not change is the
    'missing data never counts as evidence' rule — a lead whose ad-pixel job
    never succeeded (site unreachable, fetch failed) has NO evidence either
    way, and must not be rewarded as if absence of ads were confirmed."""
    ad_pixel = results.get("ad_pixel_detect")
    if ad_pixel is None:
        return False
    return not ad_pixel.get("ad_platforms_detected")


def _recent_award_passed(results: dict[str, dict]) -> bool:
    """A public contract won inside the window. Unlike the other signals this
    one is about timing rather than condition: it says the company has budget
    and a deadline right now, which is the difference between a good prospect
    and a good prospect worth writing to today."""
    return bool((results.get("_procurement") or {}).get("notice_number"))


_SIGNAL_EVALUATORS = {
    "financial_growth": _financial_growth_passed,
    "ad_spend": _ad_spend_passed,
    "tech_failure": _tech_failure_passed,
    "ux_failure": _ux_failure_passed,
    "recent_award": _recent_award_passed,
    "active_and_incorporated": _active_and_incorporated_passed,
    "no_ad_spend": _no_ad_spend_passed,
}

# How long a won contract stays a reason to write. Six months is well past the
# 2-to-6 week window where a trigger is hottest, but the money and the project
# are still live, and a lead that scores on it is ranked, not sent blindly.
AWARD_WINDOW_DAYS = 180


async def score_lead(lead_id) -> dict | None:
    """Recompute one lead's score from its latest succeeded job per scraper.
    Returns {score, flag, signals} or None when the lead/lens is gone."""
    pool = await get_pool()
    lens = await pool.fetchrow(
        """select l.signal_weights, l.priority_threshold
           from leads ld join lenses l on l.id = ld.lens_id
           where ld.id = $1""",
        lead_id,
    )
    if lens is None:
        return None

    rows = await pool.fetch(
        """select distinct on (scraper_key) scraper_key, result
           from scrape_jobs
           where lead_id = $1 and status = 'succeeded' and result is not null
           order by scraper_key, finished_at desc""",
        lead_id,
    )
    # jsonb arrives as dicts already (db.py registers a json codec).
    results = {r["scraper_key"]: r["result"] for r in rows}

    # Procurement is not a scrape: it is a standing feed keyed on IČO, so it is
    # read here rather than run per lead. Stored under a reserved key so the
    # evaluators keep their single-argument shape.
    award = await pool.fetchrow(
        """select a.notice_number, a.buyer_name, a.title, a.amount, a.currency,
                  a.publication_date, a.source_url
           from leads l
           join companies c on c.id = l.company_id
           join procurement_awards a
             on a.country = c.country and a.winner_ico = c.ico
           where l.id = $1
             and a.publication_date >= current_date - $2::int
           order by a.publication_date desc
           limit 1""",
        lead_id, AWARD_WINDOW_DAYS,
    )
    if award:
        results["_procurement"] = dict(award)

    weights = lens["signal_weights"]
    signals: dict[str, bool] = {}
    score = 0
    for signal, weight in weights.items():
        evaluator = _SIGNAL_EVALUATORS.get(signal)
        if evaluator is None:
            log.warning("lens weight %r has no evaluator; ignored", signal)
            continue
        passed = evaluator(results)
        signals[signal] = passed
        if passed:
            score += int(weight)

    flag = "HIGH_PRIORITY_WASTE" if score >= lens["priority_threshold"] else None
    await pool.execute(
        """update leads
           set priority_score = $2, priority_flag = $3, signals = $4,
               updated_at = now()
           where id = $1""",
        lead_id, score, flag, signals,
    )
    return {"score": score, "flag": flag, "signals": signals}


async def score_if_complete(lead_id) -> dict | None:
    """Called by the worker after each job finishes: score once the lead has
    no jobs still queued or running. Idempotent — concurrent double-scoring
    writes the same values."""
    if lead_id is None:
        return None
    pool = await get_pool()
    pending = await pool.fetchval(
        """select count(*) from scrape_jobs
           where lead_id = $1 and status in ('queued', 'running')""",
        lead_id,
    )
    if pending:
        return None
    return await score_lead(lead_id)
