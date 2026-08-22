"""The ingest: what it keeps, what it maps, and which lane it is walking.

Three properties, and the first two are the ones 0035 put at risk.

Keeping must not depend on a unit's id. The old floor refused everything below
1 750 000 on the reasoning that older units are dissolved shells; measured
website rates by band (18.0% / 14.0% / 12.0%, n=50) say the bands are
indistinguishable, so age is not evidence of anything and must not re-enter
the keep decision by the back door.

The address must survive the mapping. Every field asserted below was already
in the detail response and already being discarded, so a regression here costs
nothing visible and silently un-does the whole of Step 2.

And the two lanes must not share a cursor: the backfill's position through
2.6 million historical ids is not the recent lane's position through
yesterday's changes, and one blocking the other is exactly the failure the
single-cursor design had.

Pure-function tests, no database: keep() and to_row() take the registry's own
response shape, which is what makes them worth asserting against.
"""

import os
import pathlib
from datetime import date

import httpx
import pytest

os.environ["ANFAIR_RUN_WORKER"] = "0"

from app import sourcing  # noqa: E402


def _detail(**over) -> dict:
    """A live s.r.o. as the register returns it, with every field the ingest
    reads. Overrides are what each test is actually about."""
    base = {
        "ico": "51234567",
        "nazovUJ": "Testovacia firma s.r.o.",
        "pravnaForma": "112",
        "skNace": "6201",
        "kraj": "SK041",
        "mesto": "Poprad",
        "ulica": "Hlavná 12",
        "psc": "05801",
        # A LAU code, not a readable district -- verified against the live
        # API, which answers SK0422 for Košice IV and SK0418 for Sabinov.
        # Anything showing this to a person has to map it first.
        "okres": "SK0417",
        "datumZalozenia": "2014-03-01",
        "datumPoslednejUpravy": "2026-07-14",
        # Also a code, also verified live: the register answers "04", "11",
        # "21", never a word. Stored unparsed; nothing ranks on it.
        "velkostOrganizacie": "04",
        "idUctovnychZavierok": [1, 2, 3],
    }
    base.update(over)
    return base


# ── keep(): the decision that must not know about unit ids ──────────────────

def test_a_live_sro_is_kept():
    assert sourcing.keep(_detail())


def test_an_as_is_kept():
    assert sourcing.keep(_detail(pravnaForma="121"))


@pytest.mark.parametrize("form", ["111", "301", "421", None])
def test_other_legal_forms_are_dropped(form):
    """The shell-company filter. Only s.r.o. and a.s. are worth writing to."""
    assert not sourcing.keep(_detail(pravnaForma=form))


def test_a_dissolved_unit_is_dropped():
    assert not sourcing.keep(_detail(datumZrusenia="2019-11-30"))


@pytest.mark.parametrize("name", [
    "Zaniknuta firma s.r.o. v likvidácii",
    "Padnuta firma s.r.o. v konkurze",
])
def test_liquidation_and_bankruptcy_in_the_name_are_dropped(name):
    assert not sourcing.keep(_detail(nazovUJ=name))


@pytest.mark.parametrize("missing", ["ico", "nazovUJ"])
def test_a_unit_with_no_ico_or_no_name_is_dropped(missing):
    """No IČO is no identity, and no name is nothing to address a letter to."""
    assert not sourcing.keep(_detail(**{missing: None}))


def test_keep_ignores_the_units_age_entirely():
    """The regression 0035 is most likely to suffer: a floor creeping back in.

    A 1992 unit and a 2025 unit that differ in nothing else must be decided
    identically. keep() is not handed an id at all, which is the structural
    version of this guarantee -- this asserts the behaviour anyway, because
    the previous design's floor lived one caller up."""
    ancient = _detail(datumZalozenia="1992-01-15",
                      datumPoslednejUpravy="1998-04-02")
    modern = _detail(datumZalozenia="2025-01-15",
                     datumPoslednejUpravy="2026-08-01")
    assert sourcing.keep(ancient) is sourcing.keep(modern) is True


# ── to_row(): the address that used to be thrown away ───────────────────────

_COLUMNS = (
    "ico", "name", "nace_code", "region", "municipality",
    "municipality_folded", "street", "postal_code", "district", "legal_form",
    "established_on", "register_updated_on", "org_size", "raw",
)


def _mapped(detail: dict) -> dict:
    return dict(zip(_COLUMNS, sourcing.to_row(detail)))


def test_the_whole_address_is_mapped():
    row = _mapped(_detail())
    assert row["municipality"] == "Poprad"
    assert row["street"] == "Hlavná 12"
    assert row["postal_code"] == "05801"
    assert row["district"] == "SK0417"
    assert row["region"] == "SK041"


def test_the_ranking_and_identity_fields_are_mapped():
    row = _mapped(_detail())
    assert row["ico"] == "51234567"
    assert row["nace_code"] == "6201"
    assert row["legal_form"] == "112"
    assert row["org_size"] == "04"
    assert row["established_on"] == date(2014, 3, 1)
    assert row["register_updated_on"] == date(2026, 7, 14)


def test_statement_count_still_rides_along_in_raw():
    """The one pre-existing hint. Three consumers rank on it."""
    assert _mapped(_detail())["raw"] == {"statement_count": 3}
    assert _mapped(_detail(idUctovnychZavierok=None))["raw"] == {
        "statement_count": 0
    }


def test_a_detail_missing_its_address_maps_to_nulls_not_blanks():
    """Absent stays absent. An empty-string city would match no filter and
    read as present to `municipality is not null`, which is worse than null."""
    row = _mapped(_detail(mesto=None, ulica=None, psc=None, okres=None))
    assert row["municipality"] is None
    assert row["street"] is None
    assert row["postal_code"] is None
    assert row["district"] is None


@pytest.mark.parametrize("bad", ["", None, "not-a-date", "0000-00-00"])
def test_an_unparseable_date_is_dropped_rather_than_guessed(bad):
    """A date we cannot read is no date, never a guessed one. established_on
    is the one the pool will eventually rank on, once the backfill has
    populated it widely enough to be worth measuring."""
    assert _mapped(_detail(datumPoslednejUpravy=bad))["register_updated_on"] is None
    assert _mapped(_detail(datumZalozenia=bad))["established_on"] is None


def test_a_timestamp_shaped_date_is_still_read():
    """The register writes plain dates, but has been seen to append a time."""
    row = _mapped(_detail(datumPoslednejUpravy="2026-07-14T00:00:00"))
    assert row["register_updated_on"] == date(2026, 7, 14)


# ── the two lanes ───────────────────────────────────────────────────────────

def test_the_lanes_do_not_share_a_cursor():
    """The point of the split. One cursor tracking both questions meant the
    backfill's position and the freshness window fought over one row."""
    assert sourcing.BACKFILL_CURSOR != sourcing.RECENT_CURSOR


def test_the_legacy_cursor_is_untouched_by_either_lane():
    """Left in place and unread, so reverting this file resumes the old
    enumeration from where it actually stopped."""
    assert sourcing.LEGACY_CURSOR not in (
        sourcing.BACKFILL_CURSOR, sourcing.RECENT_CURSOR
    )


def test_the_backfill_window_matches_everything():
    """`zmenene-od` is required, so 'no window' has to be spelled as a date
    older than the register. 2024-01-01 -- the old value -- is not that: it is
    merely old enough to be a near no-op, which is how a real filter went
    unnoticed behind the id floor."""
    assert sourcing.BACKFILL_SINCE < "1990-01-01"


@pytest.mark.asyncio
async def test_an_unknown_lane_is_refused():
    with pytest.raises(ValueError):
        await sourcing.ingest(10, "sideways")


def test_register_updated_on_is_recorded_but_never_ranked_on():
    """It was meant to be the tiebreaker and it cannot be. Sampled across all
    five id bands, 122 of 122 live companies carry the same 2026-07 stamp --
    it is a register-wide maintenance date, so ordering on it orders on a
    constant. The consumers sort `created_at asc` instead. Asserted here
    because the column is still populated, which is exactly what would tempt
    a later change to start reading it."""
    consumers = {
        "dispatch": pathlib.Path("app/dispatch.py"),
        "enrichment": pathlib.Path("app/enrichment.py"),
        "prequalify": pathlib.Path("app/prequalify.py"),
    }
    for name, path in consumers.items():
        body = path.read_text()
        assert "order by" in body.lower(), name
        # Named only in the comment explaining why it is not used.
        code = "\n".join(
            line for line in body.splitlines()
            if not line.strip().startswith(("#", "--"))
        )
        assert "register_updated_on" not in code, (
            f"{name} ranks on register_updated_on, which is a constant"
        )
        assert "c.created_at asc" in code, name


def test_no_consumer_ranks_on_import_recency():
    """The regression 0035 could have caused. `updated_at desc` put whatever
    the backfill imported last night at the head of every queue."""
    for path in ("app/dispatch.py", "app/enrichment.py", "app/prequalify.py"):
        code = "\n".join(
            line for line in pathlib.Path(path).read_text().splitlines()
            if not line.strip().startswith(("#", "--"))
        )
        assert "updated_at desc" not in code, path


def test_the_module_no_longer_carries_a_unit_floor():
    """0035's actual deliverable. Named explicitly because the constant is
    what a well-meaning throughput fix would put back."""
    assert not hasattr(sourcing, "MODERN_UNIT_FLOOR")


@pytest.mark.asyncio
async def test_a_failed_listing_ends_the_pass_instead_of_killing_it(monkeypatch):
    """The backfill is ~26 000 listing fetches over hours, and the register
    stalls for a second at a time under load. `_get` already retries three
    times; when those are exhausted the pass has to stop, not raise.

    This is not hypothetical. A full sweep died at cursor 9 000 on exactly
    this -- three consecutive ReadErrors on one listing -- and took the
    remaining 2.6 million ids with it. The cursor is committed page by page,
    so ending the pass costs the page in flight and nothing else.

    The backfill lane deliberately: it only reads its cursor row, so a test
    that fails on the first call cannot move a real lane's position. The
    ceiling is lifted because the real sweep has finished, and a finished lane
    returns before it asks for a listing at all."""
    async def _dead(client, path, **params):
        raise httpx.ReadError("connection died mid-response")

    # The real backfill has since reached the ceiling, and a finished lane
    # returns before it ever asks for a listing. Lifting the ceiling for this
    # test puts the lane back in the state the behaviour belongs to; nothing
    # is written, because the failure happens on the first call.
    monkeypatch.setattr(sourcing, "UNIT_CEILING", 10**12)
    monkeypatch.setattr(sourcing, "_get", _dead)
    result = await sourcing.ingest(100, "backfill")

    assert result["interrupted"] is True
    assert result["units_seen"] == 0
    # Not marked finished. A pass that stopped early must never look like a
    # sweep that reached the ceiling, or the lane goes idle forever short.
    assert result["complete"] is False
    await sourcing.close_pool()
