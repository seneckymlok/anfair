"""Naming a town, and what happens when the town is too small.

City targeting is the first filter in this product that can legitimately
return too little. Region never could -- there are eight of them and each
holds thousands -- so "narrow to what the user said" was always safe. A town
is not: "reštaurácie v Poprade" may be four companies, and a hunt for
twenty-five that silently returns four has failed at the thing the whole
clarify module exists to prevent.

So the rule is narrow-then-widen, decided by counting rather than guessing,
and the outcome is recorded on the criteria so the confirm card can say which
way it went. A search that widened without saying so is a search that lied.

The other half of these tests is duller and more important: the register does
not store city names. It stores "Bratislava - mestská časť Nové Mesto". Every
assertion about prefixes below exists because equality matching looked correct
in review and matches nothing at all in production.
"""

import os

import pytest

os.environ["ANFAIR_RUN_WORKER"] = "0"

from app import clarify  # noqa: E402
from app.db import close_pool, get_pool  # noqa: E402
from app.taxonomy import REGION_ALIASES, TOWN_LABELS, fold  # noqa: E402

# Fixture IČOs live in the 6000000x band that conftest purges.
BRATISLAVA = [("60000091", "Velkomesto Alfa s.r.o."),
              ("60000092", "Velkomesto Beta s.r.o."),
              ("60000093", "Velkomesto Gama s.r.o.")]
POPRAD = [("60000094", "Mestecko Jedna s.r.o.")]


class _Req:
    """The slice of LensRequest that Criteria reads."""
    persona = "web_agency"
    region = "SK"
    nace_prefixes: list = []
    required_signals: list = []
    target_count = 3


async def _seed(pool):
    await pool.execute("delete from companies where ico like '6000009%'")
    # Boroughs, not bare city names -- exactly what the register answers, and
    # the reason the filter is a prefix match. If these were stored as
    # "Bratislava" the tests would pass against a filter that fails live.
    rows = [
        (ico, name, "SK010", "Bratislava - mestská časť Nové Mesto")
        for ico, name in BRATISLAVA
    ] + [
        (ico, name, "SK041", "Poprad") for ico, name in POPRAD
    ]
    for ico, name, region, city in rows:
        await pool.execute(
            """insert into companies
                 (country, ico, name, nace_code, region, municipality,
                  municipality_folded, source)
               values ('SK', $1, $2, '9910', $3, $4, $5, 'registeruz_ingest')""",
            ico, name, region, city, fold(city),
        )


def _org(pool):
    return pool.fetchval(
        """select om.org_id from organization_members om
           join auth.users u on u.id = om.user_id limit 1"""
    )


# ── reading the prompt ──────────────────────────────────────────────────────

@pytest.mark.parametrize("prompt,city,region", [
    ("firmy v Poprade", "poprad", "SK041"),
    ("reštaurácie v Bratislave", "bratislav", "SK010"),
    ("weby pre firmy v Košiciach", "kosic", "SK042"),
    ("stavebne firmy v Ziline", "zilin", "SK031"),
])
def test_a_town_yields_both_the_town_and_its_region(prompt, city, region):
    """Both, always. The town is the filter and the region is its fallback;
    which one runs is decided later, against the pool."""
    assert city in clarify._mentions_city(prompt)
    assert region in clarify._mentions_region(prompt)


def test_a_prompt_naming_nowhere_stays_nationwide():
    """The default the product is built around, and 0d9240e reinforced."""
    assert clarify._mentions_city("najdi mi 10 firiem so slabym webom") == []
    assert clarify._mentions_region("najdi mi 10 firiem so slabym webom") == []


def test_a_region_named_directly_is_not_read_as_a_town():
    """"Košický kraj" is the region, and there is no town filter to apply."""
    assert clarify._mentions_region("firmy v Košickom kraji") == ["SK042"]
    assert clarify._mentions_city("firmy v Košickom kraji") == ["kosic"]


def test_every_alias_is_stored_folded():
    """They are matched against folded prompt text *and* used as the SQL
    prefix, so an accented or capitalised key would silently match nothing on
    both sides at once."""
    for alias in REGION_ALIASES:
        assert alias == fold(alias), alias


def test_every_alias_has_a_readable_name():
    """The stems are truncated so they match declensions and boroughs, which
    makes them unshowable: the confirm card must never print "v bratislav"."""
    assert set(REGION_ALIASES) == set(TOWN_LABELS)


def test_the_bratislava_alias_is_short_enough_to_catch_a_borough():
    """The specific bug this design exists to avoid. "bratislava" as a key
    would still match the prompt, and would then be prefix-matched against
    "bratislava - mestska cast nove mesto" -- which happens to work -- but
    "kosic" must also catch "Košice - mestská časť Sever"."""
    for alias, sample in (
        ("bratislav", "Bratislava - mestská časť Nové Mesto"),
        ("kosic", "Košice - mestská časť Sever"),
    ):
        assert fold(sample).startswith(alias)


# ── the folding both ends share ─────────────────────────────────────────────

@pytest.mark.asyncio
async def test_python_folding_and_the_sql_backfill_agree():
    """0036 backfills municipality_folded with translate(); every row after it
    is folded by taxonomy.fold in Python. If the two disagree on one letter,
    the city filter misses exactly the towns containing it -- silently, and
    only for companies imported before the migration."""
    pool = await get_pool()
    samples = [
        "Bratislava - mestská časť Nové Mesto", "Košice - mestská časť Sever",
        "Žilina", "Banská Bystrica", "Prešov", "Šaľa", "Ľubochňa",
        "Dolný Kubín", "Veľký Krtíš", "Námestovo", "Čadca", "Ružomberok",
        "Ďurďošík", "Hlohovec", "Púchov", "Tvrdošín", "Nitra",
    ]
    rows = await pool.fetch(
        """select s, translate(lower(s),
                               'áäčďéěíĺľňóôŕřšťúůýž',
                               'aacdeeillnoorrstuuyz') folded
           from unnest($1::text[]) s""",
        samples,
    )
    for row in rows:
        assert row["folded"] == fold(row["s"]), row["s"]
    await close_pool()


# ── narrowing, and widening when it is too thin ─────────────────────────────

@pytest.mark.asyncio
async def test_a_town_with_enough_companies_holds():
    """Three Bratislava companies, a hunt for three: the town stands."""
    pool = await get_pool()
    await _seed(pool)
    criteria = clarify.Criteria(_Req(), region_codes=["SK010"],
                                cities=["bratislav"], count=3)
    await clarify.resolve_place(pool, await _org(pool), criteria)
    assert criteria.place_resolution == "city"
    assert criteria.cities == ["bratislav"]
    await pool.execute("delete from companies where ico like '6000009%'")
    await close_pool()


async def _thicker_than(pool, org, cities, regions) -> int:
    """A target count the town provably cannot fill.

    Not a literal, deliberately. The pool is real and growing -- the backfill
    adds Poprad companies by the hour -- so "a hunt for three" stopped being
    more than the town holds somewhere between 19 000 and 60 000 rows, and the
    test silently became an assertion about pool size instead of about the
    widening rule. Counting first keeps it about the rule at any pool size."""
    from app.dispatch import count_matching
    have = await count_matching(pool, org, "SK", [], regions=regions,
                                cities=cities)
    return have + 5


@pytest.mark.asyncio
async def test_a_town_too_thin_widens_to_its_region():
    """More leads than Poprad holds. Someone asking for more than the town has
    means the area, so the region carries it -- and the criteria say so rather
    than reporting a town search that did not happen."""
    pool = await get_pool()
    await _seed(pool)
    org = await _org(pool)
    count = await _thicker_than(pool, org, ["poprad"], ["SK041"])
    criteria = clarify.Criteria(_Req(), region_codes=["SK041"],
                                cities=["poprad"], count=count)
    await clarify.resolve_place(pool, org, criteria)
    assert criteria.place_resolution == "region"
    assert criteria.cities == []
    assert criteria.region_codes == ["SK041"]
    # Remembered, or the confirm card cannot tell the user it widened.
    assert criteria.widened_from == ["poprad"]
    assert criteria.as_dict()["widened_from_labels"] == ["Poprad"]
    await pool.execute("delete from companies where ico like '6000009%'")
    await close_pool()


@pytest.mark.asyncio
async def test_the_borough_form_is_matched_by_the_bare_city_name():
    """The whole reason for the folded prefix column. These three companies
    are stored under a borough; a prompt saying "Bratislava" must still find
    them, or city targeting is a filter that matches nothing in production."""
    pool = await get_pool()
    await _seed(pool)
    org = await _org(pool)
    from app.dispatch import count_matching

    n = await count_matching(pool, org, "SK", ["99"], cities=["bratislav"])
    assert n >= 3
    await pool.execute("delete from companies where ico like '6000009%'")
    await close_pool()


@pytest.mark.asyncio
async def test_naming_no_town_leaves_the_search_nationwide():
    """No town, no narrowing, and no claim that a place was resolved."""
    pool = await get_pool()
    criteria = clarify.Criteria(_Req(), count=3)
    await clarify.resolve_place(pool, await _org(pool), criteria)
    assert criteria.place_resolution is None
    assert criteria.cities == []
    await close_pool()


@pytest.mark.asyncio
async def test_the_city_filter_never_widens_past_what_was_asked():
    """Widening drops the town and keeps the region. It must never drop the
    region too and quietly go nationwide."""
    pool = await get_pool()
    await _seed(pool)
    org = await _org(pool)
    criteria = clarify.Criteria(
        _Req(), region_codes=["SK041"], cities=["poprad"],
        count=await _thicker_than(pool, org, ["poprad"], ["SK041"]),
    )
    await clarify.resolve_place(pool, org, criteria)
    assert criteria.region_codes == ["SK041"]
    await pool.execute("delete from companies where ico like '6000009%'")
    await close_pool()


# ── asking about a town, but only when it changes the answer ────────────────

@pytest.mark.asyncio
async def test_a_clustered_industry_offers_its_towns():
    """The one case the question exists for. Advertising sits 55.3% inside its
    three largest towns on the complete pool, so which town is asked about
    decides which companies the hunt ever sees."""
    pool = await get_pool()
    org = await _org(pool)
    options = await clarify._city_options(pool, org, ["73"])
    assert len(options) > 1
    labels = [o["label"] for o in options]
    assert "Bratislava" in labels
    # Readable names, never the truncated stems the filter matches on.
    assert "bratislav" not in labels
    # Live counts, same contract as every other option in this module.
    assert all(o["count"] > 0 for o in options)
    await close_pool()


@pytest.mark.asyncio
async def test_a_nationwide_industry_offers_nothing():
    """Construction is spread across the country: at the median division the
    three largest towns hold 37.1%, and asking would be a form field rather
    than a clarification."""
    pool = await get_pool()
    org = await _org(pool)
    assert await clarify._city_options(pool, org, ["41"]) == []
    await close_pool()


@pytest.mark.asyncio
async def test_an_unknown_industry_is_never_asked_about_by_town():
    """Concentration cannot be computed against an industry nobody has named,
    so the question can never fire in the same pass that asks about one."""
    pool = await get_pool()
    org = await _org(pool)
    assert await clarify._city_options(pool, org, []) == []
    await close_pool()


@pytest.mark.asyncio
async def test_a_prompt_that_named_a_town_is_not_asked_again():
    """Naming a town narrows to it. Asking after that is a form field."""
    pool = await get_pool()
    criteria = clarify.Criteria(_Req(), cities=["kosic"], count=3)
    criteria.nace_prefixes = ["73"]
    questions = await clarify.build_questions(
        pool, await _org(pool), "reklamné agentúry v Košiciach", criteria, set()
    )
    assert not any(q["id"] == "city" for q in questions)
    await close_pool()


@pytest.mark.asyncio
async def test_the_town_question_never_pushes_past_the_question_ceiling():
    """MAX_QUESTIONS is the contract that keeps clarify from becoming a form,
    and a fourth question would break it silently."""
    pool = await get_pool()
    criteria = clarify.Criteria(_Req(), count=None)
    criteria.nace_prefixes = ["73"]
    questions = await clarify.build_questions(
        pool, await _org(pool), "najdi mi firmy", criteria, set()
    )
    assert len(questions) <= clarify.MAX_QUESTIONS
    await close_pool()
