"""The domain index: what it parses, what it refuses, and what it never says.

Three properties, and the last is the one that protects the product.

The parse must survive the file changing shape. The header is found by its
text, not its line number, so a preamble that grows by one line cannot shift
every field by one and quietly write nonsense into the index.

The refresh must refuse a bad download. A truncated file or an error page
served with a 200 would otherwise overwrite a good index with a worse one, and
the index is only useful because it is complete.

And a match is never a website. Name-slug matching is 90.6% precise, so about
one proposal in eleven belongs to a different company that slugs the same way.
Writing that into `website_url` would corrupt the one column the whole product
reads, silently, because a wrong domain still fetches and still grades. The
proposal lands in `website_candidate` and only prequalify's existing homepage
fetch can promote it.

The registrant column is asserted absent rather than merely unused: it is
personal data for the 235 574 registrants holding a single domain, and "we do
not select it" is a weaker claim than "it is not there".
"""

import os
import uuid

import httpx
import pytest

os.environ["ANFAIR_RUN_WORKER"] = "0"

from app import domains  # noqa: E402
from app.db import close_pool, get_pool  # noqa: E402

# A file in the real shape: six comment lines, the column header, then rows.
_FILE = """\
-- Generovany dna / Generated on: 21.08.2026
-- domains.txt - zoznam registrovanych domen v zivom stave
-- domena - nazov domeny / domain name
-- ID reg - Identifikator registratora domeny / Registrar identifier
-- ID drzitela - Identifikator drzitela domeny / Registrant identifier
-- NS - NS zaznamy pre domenu oddelene ciarkou / NS domain records comma separated
domena;ID reg;ID drzitela;NS;datum exspiracie
eset.sk;WEBG-0001;ESET-0001-3959;dns1.p04.nsone.net,dns2.p04.nsone.net;21.09.2026
mala.sk;MIRO-0433;H1018923;ns.websupport.sk,ns2.websupport.sk;05.10.2027
bezdatumu.sk;HILB-0001;H1325905;ns.qxp.sk;nedatum
"""


# ── parsing ─────────────────────────────────────────────────────────────────

def test_the_rows_parse_into_domain_expiry_provider():
    rows = domains.parse(_FILE)
    assert len(rows) == 3
    assert rows[0][0] == "eset.sk"
    assert rows[0][1].isoformat() == "2026-09-21"
    assert rows[0][2] == "nsone.net"


def test_the_registrant_column_never_survives_the_parse():
    """The one place in this process where it exists is the split. Every
    registrant identifier in the fixture is asserted gone, because "we do not
    store it" has to be a property of the data, not of the SQL."""
    parsed = repr(domains.parse(_FILE))
    for registrant in ("ESET-0001-3959", "H1018923", "H1325905"):
        assert registrant not in parsed
    for registrar in ("WEBG-0001", "MIRO-0433", "HILB-0001"):
        assert registrar not in parsed


def test_an_unparseable_expiry_is_dropped_rather_than_guessed():
    """The expiry drives a timing signal; a guessed date would put a company
    in the ninety-day window on a day nobody chose."""
    rows = {r[0]: r for r in domains.parse(_FILE)}
    assert rows["bezdatumu.sk"][1] is None


def test_the_header_is_found_by_its_text_not_its_line_number():
    """A preamble that grows by a line must not shift every field by one."""
    extra = _FILE.replace(
        "-- Generovany dna", "-- Nova poznamka od SK-NIC\n-- Generovany dna", 1
    )
    assert domains.parse(extra) == domains.parse(_FILE)


def test_a_file_without_the_header_is_refused():
    """An error page served with a 200 parses to zero rows and would otherwise
    look like an empty day."""
    with pytest.raises(ValueError):
        domains.parse("<html><body>503</body></html>")


@pytest.mark.parametrize("ns,expected", [
    ("ns.websupport.sk,ns2.websupport.sk", "websupport.sk"),
    ("dorthy.ns.cloudflare.com,walt.ns.cloudflare.com", "cloudflare.com"),
    ("", None),
    ("localhost", None),
])
def test_the_provider_reduces_to_one_apex(ns, expected):
    """Two nameservers at one provider are one provider: 35.9% of the file
    sits behind websupport alone, which is only visible once the individual
    hostnames collapse."""
    assert domains.ns_provider(ns) == expected


# ── the slug ────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("name,expected", [
    ("ESET, spol. s r.o.", "eset.sk"),
    ("MÄSO PARÍŽEK, s.r.o.", "masoparizek.sk"),
    ("IZOTOPCENTRUM, s.r.o.", "izotopcentrum.sk"),
])
def test_the_whole_name_folds_into_the_first_slug(name, expected):
    assert domains.slugs(name)[0] == expected


def test_the_first_token_alone_is_never_offered():
    """The bug this rule exists to prevent. website_discovery offers the first
    token because it then fetches the page and demands the ICO; this index has
    no such gate at match time, and measured over 5 000 pool companies the
    first-token stem matched 26.1% while 19.9% matched on nothing else --
    centrum.sk for "Centrum duševného zdravia", real.sk for "REAL Pro
    SERVICE". Handing those out is noise with a plausible shape."""
    proposed = domains.slugs("Centrum duševného zdravia, s.r.o.")
    assert "centrum.sk" not in proposed
    assert domains.slugs("REAL Pro SERVICE, s.r.o.")[0] == "realproservice.sk"


def test_a_name_that_folds_to_nothing_proposes_nothing():
    assert domains.slugs("s.r.o.") == []
    assert domains.slugs("") == []


# ── the index, and what a match is allowed to claim ─────────────────────────

@pytest.mark.asyncio
async def test_a_short_file_is_refused_rather_than_written(monkeypatch):
    """A truncated download must not overwrite a complete index: yesterday's
    index is right far more often than a partial one."""
    monkeypatch.setattr(domains, "parse", lambda text: [("a.sk", None, None)])

    class _Resp:
        text = "x"
        def raise_for_status(self): pass

    class _Client:
        async def __aenter__(self): return self
        async def __aexit__(self, *a): return False
        async def get(self, url): return _Resp()

    monkeypatch.setattr(domains.httpx, "AsyncClient", lambda **kw: _Client())
    with pytest.raises(ValueError, match="refusing to overwrite"):
        await domains.refresh_index()


@pytest.mark.asyncio
async def test_a_match_is_a_candidate_and_never_a_website():
    """The rule the whole design rests on. A proposal is stored where nothing
    reads it as a fact; `website_url` stays null until something proves it."""
    pool = await get_pool()
    ico = "60000081"
    domain = f"anfairtest{uuid.uuid4().hex[:8]}.sk"
    slug = domain[:-3]
    await pool.execute("delete from companies where ico = $1", ico)
    # created_at in 2000 so the fixture is first in match_pool's queue, which
    # orders oldest-in-pool first. Without it the batch has to be widened to
    # the whole pool to be sure of reaching the fixture -- which is how an
    # earlier version of this test proposed candidates for 17 322 real
    # companies as a side effect of asserting one thing about one row.
    await pool.execute(
        """insert into companies (country, ico, name, source, created_at)
           values ('SK', $1, $2, 'registeruz_ingest',
                   timestamptz '2000-01-01')""",
        ico, f"{slug} s.r.o.",
    )
    await pool.execute(
        "insert into domain_index (domain) values ($1) on conflict do nothing",
        domain,
    )

    await domains.match_pool(limit=1)

    row = await pool.fetchrow(
        """select website_url, website_candidate, website_verification
             from companies where ico = $1""",
        ico,
    )
    assert row["website_candidate"] == domain
    assert row["website_url"] is None, "a candidate must never become a website"
    assert row["website_verification"] is None

    await pool.execute("delete from companies where ico = $1", ico)
    await pool.execute("delete from domain_index where domain = $1", domain)
    await close_pool()


@pytest.mark.asyncio
async def test_a_company_with_no_matching_domain_is_left_alone():
    """An unmatched company is an honest state, not a gap to fill with the
    closest thing available."""
    pool = await get_pool()
    ico = "60000082"
    await pool.execute("delete from companies where ico = $1", ico)
    await pool.execute(
        """insert into companies (country, ico, name, source, created_at)
           values ('SK', $1, $2, 'registeruz_ingest',
                   timestamptz '2000-01-01')""",
        ico, f"nieconeexistuje{uuid.uuid4().hex[:10]} s.r.o.",
    )
    await domains.match_pool(limit=1)
    row = await pool.fetchrow(
        "select website_candidate from companies where ico = $1", ico
    )
    assert row["website_candidate"] is None
    await pool.execute("delete from companies where ico = $1", ico)
    await close_pool()


# ── verification: three outcomes, not two ───────────────────────────────────

async def _candidate(pool, ico, name, domain):
    await pool.execute("delete from companies where ico = $1", ico)
    await pool.execute(
        """insert into companies
             (country, ico, name, source, website_candidate,
              website_candidate_at)
           values ('SK', $1, $2, 'registeruz_ingest', $3,
                   timestamptz '2000-01-01')""",
        ico, name, domain,
    )


def _serves(page: str | None):
    """A _fetch_text stand-in: `None` is an unreachable host, a string is a
    page that was read.

    Always paired with limit=1 and a fixture dated to 2000 so it sorts first:
    the pool holds real candidates, and a stub that answered for one of those
    would write a fake website onto a real company."""
    async def fake(client, url):
        return None if page is None else ("https://x.sk", page)
    return fake


@pytest.mark.asyncio
async def test_a_proven_candidate_becomes_the_website(monkeypatch):
    """The ICO on the page is the strong proof: Slovak law puts it in the
    imprint, so a site carrying it is the company's own."""
    pool = await get_pool()
    await _candidate(pool, "60000083", "Dokazatelna firma s.r.o.", "x.sk")
    monkeypatch.setattr(domains, "_fetch_text",
                        _serves("kontakt IČO 60000083 koniec"))
    await domains.verify_candidates(limit=1)
    row = await pool.fetchrow(
        """select website_url, website_verification, website_candidate
             from companies where ico = '60000083'"""
    )
    assert row["website_url"] == "https://x.sk"
    assert row["website_verification"] == "ico_match"
    assert row["website_candidate"] is None
    await pool.execute("delete from companies where ico = '60000083'")
    await close_pool()


@pytest.mark.asyncio
async def test_a_disproved_candidate_is_dropped_and_not_promoted(monkeypatch):
    """A page that was read and proves nothing is a real negative. The
    candidate goes, and `website_url` stays null -- 'no verifiable website' is
    a truthful answer and this product prefers it to a guess."""
    pool = await get_pool()
    await _candidate(pool, "60000084", "Cudzia firma s.r.o.", "x.sk")
    monkeypatch.setattr(domains, "_fetch_text",
                        _serves("stránka úplne inej firmy"))
    await domains.verify_candidates(limit=1)
    row = await pool.fetchrow(
        """select website_url, website_candidate, website_checked_at
             from companies where ico = '60000084'"""
    )
    assert row["website_url"] is None
    assert row["website_candidate"] is None
    assert row["website_checked_at"] is not None, "must not be re-fetched forever"
    await pool.execute("delete from companies where ico = '60000084'")
    await close_pool()


@pytest.mark.asyncio
async def test_an_unreachable_candidate_is_kept_rather_than_discarded(monkeypatch):
    """The distinction that matters, and the one the first version got wrong.

    A host that could not be read proves nothing either way, so treating it as
    a rejection lets one bad minute delete a correct proposal permanently.
    Measured on the first real run: of 200 candidates, 86 were unreachable and
    only 18 were genuinely disproved -- so conflating the two threw away four
    times more than it decided."""
    pool = await get_pool()
    await _candidate(pool, "60000085", "Nedostupna firma s.r.o.", "x.sk")
    monkeypatch.setattr(domains, "_fetch_text", _serves(None))
    result = await domains.verify_candidates(limit=1)
    row = await pool.fetchrow(
        """select website_url, website_candidate, website_checked_at
             from companies where ico = '60000085'"""
    )
    assert row["website_candidate"] == "x.sk", "an unread page decides nothing"
    assert row["website_url"] is None
    assert row["website_checked_at"] is None
    assert result["unreachable"] >= 1
    await pool.execute("delete from companies where ico = '60000085'")
    await close_pool()


@pytest.mark.asyncio
async def test_the_match_queue_advances_past_companies_it_cannot_match():
    """The bug this column exists for.

    A company the index cannot match keeps a null candidate, so a queue keyed
    on "has no candidate yet" selects it again on the next pass and every pass
    after. Measured before the fix: 1 581 consecutive passes reconsidered the
    same 5 000 companies and proposed nothing, while 370 000 behind them were
    never looked at once. The hourly job would have done this forever."""
    pool = await get_pool()
    icos = ["60000086", "60000087"]
    await pool.execute("delete from companies where ico = any($1)", icos)
    for ico in icos:
        await pool.execute(
            """insert into companies (country, ico, name, source, created_at)
               values ('SK', $1, $2, 'registeruz_ingest',
                       timestamptz '2000-01-01')""",
            ico, f"nezhoda{uuid.uuid4().hex[:12]} s.r.o.",
        )

    first = await domains.match_pool(limit=1)
    assert first["matched"] == 0, "fixture must not match anything"
    # The same call again must reach the *second* company, not re-offer the
    # first -- which is exactly what the old queue did.
    second = await domains.match_pool(limit=1)
    assert second["considered"] == 1

    stamped = await pool.fetchval(
        """select count(*) from companies
           where ico = any($1) and domain_matched_at is not null""",
        icos,
    )
    assert stamped == 2, "both must be recorded as offered"

    # And an unmatched company is never marked as having no website: nothing
    # fetched a page, so nothing learned that.
    unchecked = await pool.fetchval(
        """select count(*) from companies
           where ico = any($1) and website_checked_at is null""",
        icos,
    )
    assert unchecked == 2

    await pool.execute("delete from companies where ico = any($1)", icos)
    await close_pool()


@pytest.mark.asyncio
async def test_an_unreachable_candidate_is_given_up_on_eventually(monkeypatch):
    """Keeping an unreachable candidate is right once and wrong forever.

    43% of candidates are unreachable on any given pass, so without a bound
    the queue never empties and the dead hosts are re-fetched on every lap --
    roughly 46 000 of 111 154 would have cycled indefinitely. Three attempts,
    then it is settled as "no verifiable website", which is what
    website_discovery has always called finding nothing."""
    pool = await get_pool()
    ico = "60000088"
    await _candidate(pool, ico, "Vzdy mrtva firma s.r.o.", "x.sk")
    monkeypatch.setattr(domains, "_fetch_text", _serves(None))

    for attempt in range(1, domains.MAX_VERIFY_ATTEMPTS):
        await domains.verify_candidates(limit=1)
        row = await pool.fetchrow(
            """select website_candidate, website_candidate_attempts
                 from companies where ico = $1""", ico)
        assert row["website_candidate"] == "x.sk", f"kept on attempt {attempt}"
        assert row["website_candidate_attempts"] == attempt
        # Put it back at the head of the queue for the next attempt.
        await pool.execute(
            """update companies set website_candidate_at = timestamptz
               '2000-01-01' where ico = $1""", ico)

    result = await domains.verify_candidates(limit=1)
    row = await pool.fetchrow(
        """select website_url, website_candidate, website_checked_at
             from companies where ico = $1""", ico)
    assert row["website_candidate"] is None, "given up on the last attempt"
    assert row["website_url"] is None, "giving up never invents a website"
    assert row["website_checked_at"] is not None
    assert result["given_up"] == 1
    await pool.execute("delete from companies where ico = $1", ico)
    await close_pool()


@pytest.mark.asyncio
async def test_a_batch_that_fails_entirely_costs_no_attempts(monkeypatch):
    """Two hundred companies do not go offline in the same second.

    Measured over 199 live batches, 8 came back 195-200 unreachable while the
    normal range is 0-120 -- that is this machine's connectivity, and charging
    it to the candidates would spend a real site's three attempts on our own
    network."""
    pool = await get_pool()
    icos = [f"600000{n}" for n in (89, 90, 91)]
    await pool.execute("delete from companies where ico = any($1)", icos)
    for ico in icos:
        await _candidate(pool, ico, f"Firma {ico} s.r.o.", "x.sk")
    # Controls unreachable too -> genuinely our outage.
    monkeypatch.setattr(domains, "_fetch_text", _serves(None))
    monkeypatch.setattr(domains, "_BLIP_FLOOR", 3)

    result = await domains.verify_candidates(limit=3)
    assert result.get("blip") is True
    kept = await pool.fetch(
        """select website_candidate, website_candidate_attempts
             from companies where ico = any($1)""", icos)
    assert all(r["website_candidate"] == "x.sk" for r in kept)
    assert all(r["website_candidate_attempts"] == 0 for r in kept), (
        "our own outage must not spend their attempts"
    )
    await pool.execute("delete from companies where ico = any($1)", icos)
    await close_pool()


@pytest.mark.asyncio
async def test_dead_domains_at_the_tail_are_not_mistaken_for_an_outage(monkeypatch):
    """The state that broke the first version of the blip rule.

    The queue drains good candidates first, so at the tail every remaining
    candidate is a dead domain and an all-unreachable batch is simply the
    truth. Assuming an outage there refunds the attempt every time and the
    pass loops on the same rows forever -- observed live: 199 candidates
    recycled indefinitely at 73% while the network was demonstrably fine.

    A reachable control is what tells the two apart."""
    pool = await get_pool()
    icos = [f"600000{n}" for n in (92, 93, 94)]
    await pool.execute("delete from companies where ico = any($1)", icos)
    for ico in icos:
        await _candidate(pool, ico, f"Mrtva {ico} s.r.o.", "x.sk")

    async def dead_sites_live_network(client, url):
        # The controls answer; the candidates do not.
        return ("https://control", "ok") if url in domains._BLIP_CONTROLS else None

    monkeypatch.setattr(domains, "_fetch_text", dead_sites_live_network)
    monkeypatch.setattr(domains, "_BLIP_FLOOR", 3)

    result = await domains.verify_candidates(limit=3)
    assert not result.get("blip"), "a live network means these are really dead"
    charged = await pool.fetchval(
        """select min(website_candidate_attempts) from companies
             where ico = any($1)""", icos)
    assert charged == 1, "the attempt must actually be spent, or this loops"
    await pool.execute("delete from companies where ico = any($1)", icos)
    await close_pool()


@pytest.mark.asyncio
async def test_a_row_that_raises_is_still_accounted_for(monkeypatch):
    """Every row taken from the queue must produce an outcome.

    An uncaught exception used to drop the row from `outcomes` entirely: never
    settled, never deferred, its attempt never spent -- so it returned to the
    queue forever. And because `checked` counted outcomes rather than rows, a
    batch where everything raised looked exactly like an empty queue, which is
    how the supervisor announced COMPLETE with a candidate still waiting.

    Found live: mabo.sk/kontakt redirects to a malformed Location, and
    httpx.InvalidURL is not an httpx.HTTPError."""
    pool = await get_pool()
    ico = "60000095"
    await _candidate(pool, ico, "Vybuchujuca firma s.r.o.", "x.sk")

    async def explode(client, url):
        raise httpx.InvalidURL("malformed redirect")

    monkeypatch.setattr(domains, "_fetch_text", explode)
    result = await domains.verify_candidates(limit=1)

    assert result["checked"] == 1, "a row that raised was still taken from the queue"
    row = await pool.fetchrow(
        """select website_candidate_attempts from companies where ico = $1""",
        ico,
    )
    assert row["website_candidate_attempts"] == 1, "the attempt must be spent"
    await pool.execute("delete from companies where ico = $1", ico)
    await close_pool()


@pytest.mark.asyncio
async def test_a_malformed_redirect_reads_as_unreachable():
    """`_fetch_text` promises None when a page cannot be read, and a redirect
    it cannot follow is exactly that. httpx raises InvalidURL rather than an
    HTTPError for it, so the original except clause let it escape."""
    # Taken from app.domains, which imports the function directly:
    # `app.scrapers` re-exports a *function* named website_discovery, which
    # shadows the module of the same name and makes the module path unusable.
    from app.domains import _fetch_text

    class _Raises:
        async def get(self, url):
            raise httpx.InvalidURL("For absolute URLs, path must be empty ...")

    assert await _fetch_text(_Raises(), "https://x.sk/kontakt") is None
