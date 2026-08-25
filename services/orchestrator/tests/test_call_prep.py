"""Call-prep bullets: grounded the same way a letter is, priced once per call.

Two properties, and both are enforced by construction rather than by hoping
the model behaves. The schema caps bullets at four and forbids extra keys, so
a verbose answer cannot silently grow the card past what fits on a phone
screen mid-call. And the facts a company with no signals yet still returns
something -- a company row with nothing gathered is not an error, it is the
honest state most of the pool is in before prequalify reaches it.
"""

import os

import pytest

os.environ["ANFAIR_RUN_WORKER"] = "0"

from app import call_prep  # noqa: E402
from app.db import close_pool, get_pool  # noqa: E402


async def _company(pool, ico, **signals):
    await pool.execute("delete from companies where ico = $1", ico)
    return await pool.fetchval(
        """insert into companies
             (country, ico, name, source, website_url, site_signals, raw)
           values ('SK', $1, $2, 'registeruz_ingest', 'https://x.sk',
                   $3::jsonb, '{"statement_count": 6}'::jsonb)
           returning id""",
        ico, f"Firma {ico} s.r.o.", signals or None,
    )


@pytest.mark.asyncio
async def test_facts_carry_only_signals_actually_present():
    """A missing key must stay missing, not become a guessed false: `_facts`
    is what call_prep's whole grounding argument rests on, since the LLM only
    ever sees what this function decided to hand it."""
    pool = await get_pool()
    ico = "60000201"
    cid = await _company(pool, ico, tech_weak=True)

    facts = await call_prep._facts(str(cid))
    assert facts["tech_weak"] is True
    assert "https" not in facts, "unset signals must not appear as guessed values"
    assert "has_ads" not in facts
    assert facts["years_of_filed_statements"] == 6

    await pool.execute("delete from companies where ico = $1", ico)
    await close_pool()


@pytest.mark.asyncio
async def test_a_false_signal_is_carried_as_a_finding_not_dropped():
    """https: false and has_ads: false are verified absences, not gaps -- the
    prompt tells the model to say them, and it can only do that if _facts
    keeps the false value instead of treating it like a missing key."""
    pool = await get_pool()
    ico = "60000202"
    cid = await _company(pool, ico, https=False, has_ads=False)

    facts = await call_prep._facts(str(cid))
    assert facts["https"] is False
    assert facts["has_ads"] is False

    await pool.execute("delete from companies where ico = $1", ico)
    await close_pool()


@pytest.mark.asyncio
async def test_an_unknown_company_yields_nothing():
    pool = await get_pool()
    import uuid
    facts = await call_prep._facts(str(uuid.uuid4()))
    assert facts is None
    result = await call_prep.suggest_bullets(str(uuid.uuid4()))
    assert result is None
    await close_pool()


def test_the_schema_bounds_bullets_to_a_glance_at_the_phone():
    """Four is what fits on a card somebody reads mid-ring. A model that
    wanted to write ten is stopped by the schema, not by the wording of the
    prompt asking nicely for fewer."""
    props = call_prep._BULLETS_SCHEMA["properties"]
    assert props["bullets"]["maxItems"] == 4
    assert call_prep._BULLETS_SCHEMA["additionalProperties"] is False
