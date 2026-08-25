"""Fetching the recipient ahead of time, and marking that we tried.

Two properties, and the second is the one that has bitten this codebase twice.

What is found must be attributed. A phone number is only worth having if it
came from the company's own page, so the row records where it was read and how
much that placement is trusted -- contact_discovery's own rules, not a second
opinion invented here.

And every company read must be marked, found or not. A site that prints no
address is a finding; a site that could not be read is not, but it must still
be stamped, because a pass that leaves its failures unmarked reconsiders them
forever. Migration 0038 exists because the match pass did exactly that for
1 581 consecutive rounds, and 0039 because verification did it again.
"""

import os
import uuid

import pytest

os.environ["ANFAIR_RUN_WORKER"] = "0"

from app import contacts  # noqa: E402
from app.db import close_pool, get_pool  # noqa: E402


async def _company(pool, ico, site="https://x.sk"):
    """A fixture that sorts to the head of the prefetch queue at any pool size.

    The queue orders weak sites first, then oldest in the pool, so age alone is
    not enough: a real company already graded weak outranks an ungraded
    fixture, and the pass then never reaches it. That is not hypothetical --
    these tests passed until the local pool gained 3 000 graded sites.

    tech_weak plus a date in 2000 puts it first in the first group."""
    await pool.execute("delete from companies where ico = $1", ico)
    return await pool.fetchval(
        """insert into companies
             (country, ico, name, source, website_url, site_signals, created_at)
           values ('SK', $1, $2, 'registeruz_ingest', $3,
                   '{"tech_weak": true}'::jsonb, timestamptz '2000-01-01')
           returning id""",
        ico, f"Firma {ico} s.r.o.", site,
    )


@pytest.mark.asyncio
async def test_what_is_found_is_stored_with_its_provenance(monkeypatch):
    pool = await get_pool()
    ico = "60000101"
    cid = await _company(pool, ico)

    async def found(params):
        return {
            "emails": [{"value": "info@x.sk", "label": "info",
                        "confidence": "high", "page": "https://x.sk/kontakt"}],
            "phones": [{"value": "+421900000000", "confidence": "medium",
                        "page": "https://x.sk"}],
            "pages_checked": ["https://x.sk"],
        }

    monkeypatch.setattr(contacts, "contact_discovery", found)
    result = await contacts.prefetch_contacts(limit=1)

    assert result["with_phone"] == 1 and result["with_email"] == 1
    rows = await pool.fetch(
        "select kind, value, source_kind, source_url, confidence "
        "from contacts where company_id = $1 order by kind", cid)
    kinds = {r["kind"]: r for r in rows}
    assert kinds["email"]["value"] == "info@x.sk"
    assert kinds["email"]["confidence"] == "high"
    # Where it was read is kept: an address on /kontakt is offered for
    # contact, one scraped from elsewhere is a weaker claim.
    assert kinds["email"]["source_url"] == "https://x.sk/kontakt"
    assert kinds["phone"]["source_kind"] == "website"

    await pool.execute("delete from companies where ico = $1", ico)
    await close_pool()


@pytest.mark.asyncio
async def test_a_site_with_no_address_is_still_marked_as_read(monkeypatch):
    """Otherwise it is offered to every future pass forever."""
    pool = await get_pool()
    ico = "60000102"
    await _company(pool, ico)

    async def nothing(params):
        return {"emails": [], "phones": [], "pages_checked": ["https://x.sk"]}

    monkeypatch.setattr(contacts, "contact_discovery", nothing)
    await contacts.prefetch_contacts(limit=1)

    stamped = await pool.fetchval(
        "select contacts_checked_at is not null from companies where ico = $1",
        ico)
    assert stamped is True
    await pool.execute("delete from companies where ico = $1", ico)
    await close_pool()


@pytest.mark.asyncio
async def test_an_unreadable_site_is_marked_too(monkeypatch):
    """The lesson from 0038 and 0039, applied before it costs anything.

    A site that raises today may answer tomorrow, so nothing is claimed about
    it -- no contact rows are written. But it is stamped, because the
    alternative is a queue that never advances past it."""
    pool = await get_pool()
    ico = "60000103"
    cid = await _company(pool, ico)

    async def explode(params):
        raise RuntimeError("host unreachable")

    monkeypatch.setattr(contacts, "contact_discovery", explode)
    await contacts.prefetch_contacts(limit=1)

    row = await pool.fetchrow(
        """select contacts_checked_at,
                  (select count(*) from contacts where company_id = $2) n
             from companies where ico = $1""", ico, cid)
    assert row["contacts_checked_at"] is not None, "must not be reconsidered forever"
    assert row["n"] == 0, "an unreadable site claims nothing"
    await pool.execute("delete from companies where ico = $1", ico)
    await close_pool()


@pytest.mark.asyncio
async def test_a_company_with_no_website_is_never_offered():
    """There is no page to read. The index is partial for the same reason."""
    pool = await get_pool()
    ico = "60000104"
    await pool.execute("delete from companies where ico = $1", ico)
    await pool.execute(
        """insert into companies (country, ico, name, source, created_at)
           values ('SK', $1, 'Bez webu s.r.o.', 'registeruz_ingest',
                   timestamptz '2000-01-01')""", ico)
    rows = await pool.fetch(contacts._CANDIDATES_SQL, 5)
    assert all(r["website_url"] for r in rows)
    await pool.execute("delete from companies where ico = $1", ico)
    await close_pool()
