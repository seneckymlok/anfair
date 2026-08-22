"""Ask, but only when the answer changes something.

/orchestrate used to take a sentence and guess the rest: how many companies to
research (which is money), which region, which industry, and what makes a lead
worth having. Two of those guesses it then threw away — `industry_keywords` and
`required_signals` were parsed out of the prompt and read by nothing.

This module decides which of those gaps are worth one question, and answers
them with the pool rather than with the model. Region is not among them:
nationwide is the correct default, so it is only ever applied when the prompt
actually names a place. Every option carries the count
it would actually match, queried live under the same filters selection uses, so
a choice can never lead to an empty hunt. That is the same rule the rest of the
product runs on — never state what you have not verified — applied to the
question instead of the answer.

Detection is deliberately deterministic rather than a second model call. The
agent always returns a region and a count whether or not the prompt mentioned
either, so asking it "were you sure?" is worthless; reading the prompt for a
number, a place name or an industry word is cheap, debuggable, and cannot
hallucinate a confidence it does not have.
"""

import re

from .dispatch import DEFERRED_UNTIL_QUALIFIED, count_matching
from .taxonomy import (
    NACE_DIVISIONS,
    REGION_ALIASES,
    SK_REGIONS,
    fold as _fold,
    nace_label,
    region_label,
    town_label,
)

# Three at most. Past that it stops being a clarification and becomes a form,
# and the whole point is that a specific prompt runs untouched.
MAX_QUESTIONS = 3


class Criteria:
    """The resolved search, after the model's parse and the user's answers.

    A separate object rather than extra fields on LensRequest, because
    LensRequest *is* the model's tool schema — anything added there is a field
    the model gets asked to fill, and NUTS region codes are precisely what it
    cannot know. Verified: adding one put `region_codes` straight into
    model_json_schema()."""

    def __init__(self, lens_request, region_codes=None, signals=None,
                 count=None, cities=None):
        self.persona = lens_request.persona
        self.country = lens_request.region
        self.nace_prefixes = list(lens_request.nace_prefixes or [])
        self.region_codes = list(region_codes or [])
        # Folded city prefixes, matched against companies.municipality_folded.
        # Empty is the normal case: nationwide is still the default and a
        # prompt has to name a town for anything to land here.
        self.cities = list(cities or [])
        # Set by resolve_place once the pool has been counted: 'city' when the
        # town filter held, 'region' when it was too thin and widened, None
        # when no place was named at all. The confirm card reads it, because a
        # search that quietly widened must say so.
        self.place_resolution = None
        # The town that was dropped when the search widened. Kept separately
        # because `cities` is cleared on widening -- and the confirm card
        # cannot say "Poprad was too thin" from an empty list.
        self.widened_from: list[str] = []
        self.signals = list(signals or lens_request.required_signals or [])
        self.count = count or lens_request.target_count

    def as_dict(self) -> dict:
        return {
            "persona": self.persona,
            "country": self.country,
            "nace_prefixes": self.nace_prefixes,
            "region_codes": self.region_codes,
            "region_labels": [region_label(c) for c in self.region_codes],
            "cities": self.cities,
            "city_labels": [town_label(c) for c in self.cities],
            "widened_from_labels": [town_label(c) for c in self.widened_from],
            "place_resolution": self.place_resolution,
            "nace_labels": [nace_label(c) for c in self.nace_prefixes],
            "signals": self.signals,
            "count": self.count,
        }

# Signals a user can ask for by name, with the words that count as asking.
# Stems are written already folded (no diacritics), because they are matched
# against folded prompt text.
_SIGNAL_WORDS = {
    # "rychl" was here and had to go: "rýchlo rastú" is a financial statement,
    # not a complaint about a website, and it was reading as both. "pomal" is
    # the unambiguous half of that pair.
    "tech_failure": ("web", "strank", "pomal", "lighthouse", "mobil"),
    "ad_spend": ("reklam", "ads", "ppc", "kampa"),
    "financial_growth": ("rast", "trzb", "obrat", "financ"),
    # "ted" (the EU tender database) was here and matched inside "teda", one of
    # the commonest words in Slovak — every prompt containing it silently
    # claimed the user had asked for tender winners. Named sources only work as
    # stems when the name is not also a fragment of ordinary speech.
    # Both stems, not a shorter one: Slovak declension drops the second e
    # ("tendrom", "tendri"), while "tend" alone would also swallow "tendencia".
    "recent_award": ("zakazk", "tender", "tendr", "obstarava", "verejn"),
    "no_ad_spend": ("bez reklam", "neinzeruj", "ziadne reklam"),
}

_SIGNAL_LABELS = {
    "tech_failure": "Slabý web",
    "ad_spend": "Beží reklamy",
    "financial_growth": "Rastúce tržby",
    "recent_award": "Čerstvá verejná zákazka",
    "no_ad_spend": "Žiadne reklamy",
}

# Slovak number words worth recognising; beyond ten, people write digits.
_NUMBER_WORDS = (
    "jedn", "dve", "dva", "tri", "štyri", "päť", "šesť", "sedem", "osem",
    "deväť", "desať", "dvadsať", "päťdesiat",
)


def _mentions_count(prompt: str) -> bool:
    return bool(re.search(r"\d", prompt)) or any(
        w in prompt for w in _NUMBER_WORDS
    )


def _mentions_region(prompt: str) -> list[str]:
    """Region codes the prompt names, by region word or by its main town.

    Still returned when the prompt names only a town, because the region is
    the *fallback* the town narrows within: see `resolve_place`. Until 0035
    this was all a town could ever produce, `municipality` being empty for
    every company in the pool."""
    folded = _fold(prompt)
    hits: list[str] = []
    for code, label in SK_REGIONS.items():
        # "Bratislavský kraj" -> "bratisl", which also catches "v Bratislave".
        stem = _fold(label.split()[0])[:7]
        if stem in folded:
            hits.append(code)
    # Towns, which is what people actually type when they mean a region.
    for alias, code in REGION_ALIASES.items():
        if alias in folded and code not in hits:
            hits.append(code)
    return hits


def _mentions_city(prompt: str) -> list[str]:
    """Folded town prefixes the prompt names, for the narrow filter.

    The same alias keys `_mentions_region` reads, used for the other half of
    the answer: "firmy v Poprade" yields both `poprad` here and SK041 there,
    and `resolve_place` decides which of the two the hunt actually runs under.

    Returned as prefixes deliberately. The register stores "Bratislava -
    mestská časť Nové Mesto", so the key "bratislav" has to match a leading
    substring rather than a whole value — and the same shortening is what
    makes "poprad" match "Poprade" in the prompt. Both ends are folded through
    taxonomy.fold, which is the only reason they meet."""
    folded = _fold(prompt)
    return [alias for alias in REGION_ALIASES if alias in folded]


# How thin a town has to be before the search widens to its region. Below the
# number of companies the hunt intends to research, the filter cannot fill the
# request, and someone asking for twenty-five leads "v Poprade" plainly means
# the area rather than the four companies literally inside the town boundary.
# At or above it, the town is what they asked for and it is what they get.
async def resolve_place(db, org_id, criteria: "Criteria") -> None:
    """Decide between the town and its region, by counting the pool.

    Mutates `criteria` and records which way it went in `place_resolution`,
    because a search that widened silently is a search that lied about what it
    did — the confirm card states the outcome either way.

    The count is taken under the industry filter the hunt will actually run
    with, so "reštaurácie v Poprade" and "stavebné firmy v Poprade" can
    legitimately resolve differently. Same rule as every other count in this
    module: never offer a narrowing that leads to an empty hunt."""
    if not criteria.cities:
        criteria.place_resolution = None
        return
    in_city = await count_matching(
        db, org_id, criteria.country, criteria.nace_prefixes,
        regions=criteria.region_codes, cities=criteria.cities,
    )
    if in_city >= criteria.count:
        criteria.place_resolution = "city"
        return
    # Too thin. Drop the town, keep the region it sits in — which is exactly
    # the behaviour this module had before city targeting existed. The town is
    # remembered so the confirm card can name what it widened away from.
    criteria.widened_from = list(criteria.cities)
    criteria.cities = []
    criteria.place_resolution = "region"


def _mentions_signals(prompt: str) -> list[str]:
    lowered = _fold(prompt)
    # Longest-phrase first: "bez reklam" must win over "reklam", or asking for
    # the absence of ads would be read as asking for their presence.
    found: list[str] = []
    if any(w in lowered for w in _SIGNAL_WORDS["no_ad_spend"]):
        found.append("no_ad_spend")
    for key, words in _SIGNAL_WORDS.items():
        if key == "no_ad_spend" or key in found:
            continue
        if key == "ad_spend" and "no_ad_spend" in found:
            continue
        if any(w in lowered for w in words):
            found.append(key)
    return found


async def _region_options(db, org_id, nace_prefixes: list[str]) -> list[dict]:
    """Regions with the number of untouched companies each would yield, under
    the industry already chosen. Empty regions are dropped rather than offered
    and then apologised for."""
    nace_clause = ""
    params: list = [org_id]
    if nace_prefixes:
        params.append([f"{p.rstrip('%')}%" for p in nace_prefixes])
        nace_clause = f"and c.nace_code like any(${len(params)})"
    rows = await db.fetch(
        f"""select c.region, count(*) n
            from companies c
            where c.country = 'SK' and c.region is not null
              and c.source in ('registeruz_ingest', 'ted_award')
              and c.name !~* 'v likvid|v konkurz'
              {nace_clause}
              and not exists (select 1 from leads l
                              where l.org_id = $1 and l.company_id = c.id)
              and not exists (select 1 from do_not_contact d
                              where d.org_id = $1 and d.company_id = c.id)
            group by c.region order by n desc""",
        *params,
    )
    return [
        {"value": r["region"], "label": region_label(r["region"]), "count": r["n"]}
        for r in rows
        if r["n"] > 0
    ]


async def _industry_options(db, org_id, regions: list[str]) -> list[dict]:
    """The eight largest NACE divisions available, named. Only divisions this
    module can label are offered — an option reading "NACE 82" asks the user to
    know the classification, which is the opposite of clarifying."""
    region_clause = ""
    params: list = [org_id]
    if regions:
        params.append(regions)
        region_clause = f"and c.region = any(${len(params)})"
    rows = await db.fetch(
        f"""select left(c.nace_code, 2) div, count(*) n
            from companies c
            where c.country = 'SK' and c.nace_code is not null
              and c.source in ('registeruz_ingest', 'ted_award')
              and c.name !~* 'v likvid|v konkurz'
              {region_clause}
              and not exists (select 1 from leads l
                              where l.org_id = $1 and l.company_id = c.id)
              and not exists (select 1 from do_not_contact d
                              where d.org_id = $1 and d.company_id = c.id)
            group by 1 order by n desc limit 24""",
        *params,
    )
    return [
        {"value": r["div"], "label": nace_label(r["div"]), "count": r["n"]}
        for r in rows
        if r["div"] in NACE_DIVISIONS
    ][:8]


# When a town is worth asking about at all.
#
# Measured over the complete pool -- 374 648 companies, 62 NACE divisions
# holding 300+ of them. The share of a division sitting in its three largest
# towns runs 12.8% to 60.5%, median 37.1%. Ten divisions clear 50%: management
# consultancy 56.8%, advertising 55.3%, publishing 53.7%, IT 52.0% among them.
# Those are the ones where naming a town genuinely changes which companies a
# hunt sees; at the median the industry is spread across the country and the
# question would be a form field, which is what MAX_QUESTIONS exists to
# prevent.
#
# This threshold was 60% and was wrong, because it was calibrated while the
# backfill was a fifth done. On 40 divisions of a partial pool the spread ran
# to 76.1% and five divisions cleared 60%; on the finished pool the maximum is
# 60.5% and exactly one does. Concentration measured on a partly-swept pool is
# concentration of whichever id bands happened to be swept -- the numbers were
# real and the population was not.
CITY_CONCENTRATION = 0.50
_CITY_OPTIONS = 5


async def _city_options(db, org_id, nace_prefixes: list[str]) -> list[dict]:
    """The largest towns for this industry, when it has any.

    Grouped by the same folded stems the filter matches on, so an option's
    count is exactly what selecting it would return -- Bratislava's seventeen
    boroughs collapse into one Bratislava, which is both the honest count and
    the only readable one. The stems come from REGION_ALIASES as a parameter
    rather than being written into the SQL, so the offer and the filter cannot
    drift apart.

    Returns [] when the industry is not concentrated enough to be worth a
    question. The caller asks nothing in that case; nationwide remains the
    default it has always been."""
    if not nace_prefixes:
        return []
    nace = [f"{p.rstrip('%')}%" for p in nace_prefixes]
    unclaimed = """
          and c.country = 'SK' and c.nace_code like any($2)
          and c.source in ('registeruz_ingest', 'ted_award')
          and c.name !~* 'v likvid|v konkurz'
          and not exists (select 1 from leads l
                          where l.org_id = $1 and l.company_id = c.id)
          and not exists (select 1 from do_not_contact d
                          where d.org_id = $1 and d.company_id = c.id)
    """
    total = await db.fetchval(
        f"select count(*) from companies c where true {unclaimed}",
        org_id, nace,
    )
    if not total:
        return []
    rows = await db.fetch(
        f"""select a.stem, count(*) n
            from companies c
            join unnest($3::text[]) a(stem)
              on c.municipality_folded like a.stem || '%'
            where true {unclaimed}
            group by a.stem order by n desc""",
        org_id, nace, list(REGION_ALIASES),
    )
    if not rows:
        return []
    if sum(r["n"] for r in rows[:3]) / total < CITY_CONCENTRATION:
        return []
    return [
        {"value": r["stem"], "label": town_label(r["stem"]), "count": r["n"]}
        for r in rows[:_CITY_OPTIONS]
    ]


async def _signal_options(db, org_id, regions: list[str], nace_prefixes: list[str]) -> list[dict]:
    """How many pool companies already show each signal, from the cheap priors
    prequalify records. These are priors, not verdicts — the count is what the
    hunt would rank towards, not a promise of how many will score."""
    clauses: list[str] = []
    params: list = [org_id]
    if regions:
        params.append(regions)
        clauses.append(f"and c.region = any(${len(params)})")
    if nace_prefixes:
        params.append([f"{p.rstrip('%')}%" for p in nace_prefixes])
        clauses.append(f"and c.nace_code like any(${len(params)})")
    where = "\n              ".join(clauses)

    row = await db.fetchrow(
        f"""select
              count(*) filter (
                where (c.site_signals->>'tech_weak')::boolean) tech_failure,
              count(*) filter (
                where (c.site_signals->>'has_ads')::boolean) ad_spend,
              count(*) filter (
                where (c.site_signals->>'has_ads')::boolean is false
                  and (c.site_signals->>'ads_uncertain')::boolean is false
                  and c.site_signals is not null) no_ad_spend,
              count(*) filter (
                where coalesce((c.raw->>'statement_count')::int, 0) >= 2
              ) financial_growth,
              count(*) filter (
                where exists (select 1 from procurement_awards a
                              where a.country = c.country and a.winner_ico = c.ico
                                and a.publication_date >= current_date - 180)
              ) recent_award
            from companies c
            where c.country = 'SK'
              and c.source in ('registeruz_ingest', 'ted_award')
              and c.name !~* 'v likvid|v konkurz'
              {where}
              and not exists (select 1 from leads l
                              where l.org_id = $1 and l.company_id = c.id)
              and not exists (select 1 from do_not_contact d
                              where d.org_id = $1 and d.company_id = c.id)""",
        *params,
    )
    return [
        {"value": key, "label": _SIGNAL_LABELS[key], "count": row[key]}
        for key in ("recent_award", "tech_failure", "financial_growth", "ad_spend", "no_ad_spend")
        if row[key] and row[key] > 0
    ]


async def build_questions(
    db, org_id, prompt: str, criteria: "Criteria", answered: set[str]
) -> list[dict]:
    """The gaps worth one question each, in the order they narrow the search.

    Industry before region before signals, because each query is scoped by the
    answers above it: asking for a region first would offer counts that the
    industry answer then invalidates."""
    questions: list[dict] = []
    regions = criteria.region_codes
    nace = criteria.nace_prefixes

    if "industry" not in answered and not nace:
        options = await _industry_options(db, org_id, regions)
        if len(options) > 1:
            questions.append({
                "id": "industry",
                "header": "Odvetvie",
                "question": "V ktorom odvetví má Anfair hľadať?",
                "multi_select": True,
                "options": options,
            })

    # A town is asked about only when three things hold at once: the prompt
    # named no place (naming one already narrows, and re-asking would be a
    # form field), the industry is known (concentration cannot be computed
    # against an unknown one, so this never fires in the same pass that asks
    # about industry), and that industry is genuinely clustered. See
    # CITY_CONCENTRATION for what "clustered" was measured to mean.
    if (
        "city" not in answered
        and not criteria.cities
        and not regions
        and nace
        and not _mentions_region(prompt)
    ):
        options = await _city_options(db, org_id, nace)
        if len(options) > 1:
            questions.append({
                "id": "city",
                "header": "Mesto",
                "question": "Zúžiť hľadanie na mesto?",
                "multi_select": True,
                "options": options,
            })

    # Region is deliberately not asked. The whole country is the right default
    # — it is the widest, most useful search and the pool is national — so
    # there is no gap here to close, and "only ask when it matters" means not
    # making someone answer a question that already has a good answer. Naming a
    # region or a town in the prompt still narrows it (see _mentions_region),
    # and the confirm card always states which it understood.

    if (
        "signals" not in answered
        and not criteria.signals
        and not _mentions_signals(prompt)
    ):
        options = await _signal_options(db, org_id, regions, nace)
        if len(options) > 1:
            questions.append({
                "id": "signals",
                "header": "Čo hľadáme",
                "question": "Čo robí firmu dobrým leadom?",
                "multi_select": True,
                "options": options,
            })

    if "count" not in answered and not _mentions_count(prompt):
        questions.append({
            "id": "count",
            "header": "Počet",
            "question": "Koľko kvalifikovaných leadov?",
            "multi_select": False,
            # No pool count: this is a goal, not a slice of the pool.
            "options": [
                {"value": "3", "label": "3", "count": None},
                {"value": "5", "label": "5", "count": None},
                {"value": "10", "label": "10", "count": None},
                {"value": "25", "label": "25", "count": None},
            ],
        })

    return questions[:MAX_QUESTIONS]


async def estimate_cost(db, lens, count: int) -> dict:
    """What this hunt will spend, before it spends it.

    Priced from credit_costs and the lens's own scraper set, not a constant, so
    it stays correct when either changes. Two honest caveats are folded in:
    contact discovery is excluded because it only runs for leads that qualify,
    and the company count is the *planning* number — the refill loop
    over-fetches because most candidates legitimately will not clear the bar,
    so quoting `count` companies would understate the bill by roughly three
    times."""
    from .hunts import REFILL_OVERFETCH

    keys = [
        k for k in (lens["scraper_keys"] or [])
        if k not in DEFERRED_UNTIL_QUALIFIED
    ]
    rows = await db.fetch(
        "select action_key, credits from credit_costs where action_key = any($1)",
        [f"scrape.{k}" for k in keys],
    )
    per_company = sum(r["credits"] for r in rows)
    companies = count * REFILL_OVERFETCH
    return {
        "per_company": per_company,
        "companies": companies,
        # +1 for the orchestrator parse itself.
        "credits": per_company * companies + 1,
        "scrapers": len(keys),
    }
