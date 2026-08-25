"""Talking points for a call, grounded the same way a letter is.

The call queue hands somebody a company, a phone number, and two hardcoded
reasons (no HTTPS, a stale footer year). This turns everything else already
known about the company -- register age, filed years, contacts, a public
tender won -- into two to four short spoken lines, plus one question inviting
the caller to add what only a person looking at the actual page would notice.

THE GROUNDING RULE IS RAG_PIPELINE'S STEP B, UNCHANGED IN SPIRIT. A model may
state a fact here only because it is in the JSON, exactly as a drafted letter
may not invent a detail the JSON does not carry. The two features share the
argument, not the code: a spoken bullet and a written paragraph are different
enough shapes that copying STEP_B_SYSTEM verbatim would carry email-specific
rules (the sign-off, the paragraph breaks) into a feature that has none of
that, so the prompt below is its own text.

Facts are read directly by SQL here rather than through the `company_dossier`
Postgres function the web app calls. That function gates on `auth.uid()`,
which is meaningful for a browser session under RLS and is simply null on the
orchestrator's own trusted service connection -- calling it from here would
silently return nothing. See credits.py's docstring for the same distinction
made about deduct_credits.
"""

import json
import logging

from .db import get_pool
from .llm import get_provider

log = logging.getLogger("anfair.call_prep")

_BULLETS_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["bullets", "follow_up_question"],
    "properties": {
        "bullets": {
            "type": "array",
            "items": {"type": "string"},
            "minItems": 0,
            "maxItems": 4,
        },
        "follow_up_question": {"type": ["string", "null"]},
    },
}

SYSTEM = """You prepare short talking points, in Slovak, for a phone call somebody is about to make to a
company found in a public business register. They will read these on screen while the phone is
ringing, so each one has to be short enough to glance at mid-call.

You may state a fact ONLY if it appears explicitly in the JSON under <source_data>, or is a direct
arithmetic result of numbers that appear in it. If a detail would help but is not there, leave it
out. Do not hedge around a gap with vague language that implies you know it anyway ("vo vašom
odvetví", "určite máte skúsenosti s...").

An empty or false value is a verified finding, not a gap. "has_ads": false means the site was
checked and no advertising was found: say that, do not skip it as if it were unknown. A missing
key is different from a false one -- a missing key means it was never checked, and you may not
guess a value for it either way.

Naming a technology proves nothing by itself. "beží na WordPresse" is not a reason to call; a
version years out of date, or a page that takes over ten seconds to load, is. Only include a
technical fact when you can also say what is wrong with it.

Each bullet is one sentence, plain and spoken rather than written: something a person would
actually say out loud, not a report line. No bullet points characters, no bold, just the sentence.
Two to four bullets. Order them by how much they would actually move the call: the strongest
reason to call first.

If <extra_context> is present, it is something the caller personally noticed by looking at the
company's own website or social pages just now, not a measurement Anfair took. You may use it to
sharpen a bullet or replace a weak one, but always as the caller's own observation, never restated
as if Anfair had verified it. Do not invent anything beyond what they actually wrote there.

follow_up_question is your one chance to ask the caller for something a machine cannot see: a
detail only visible to a person looking at the actual page (recent posts, a redesign, a specific
phrase in their bio) that would sharpen these bullets if they typed it in. Ask a real, specific
question tied to what you already know about this company, not a generic prompt like "any other
notes?". If the source data is already strong enough that nothing would obviously help, return
null rather than inventing a question for its own sake. Never ask about <extra_context> if it is
already present -- that question has been answered.

Output only the JSON matching the schema. No prose outside it."""


async def _facts(company_id: str) -> dict | None:
    """Everything already gathered about one company, read directly rather
    than through company_dossier (see module docstring)."""
    pool = await get_pool()
    row = await pool.fetchrow(
        """select c.ico, c.name, c.municipality, c.street, c.postal_code,
                  c.nace_code, c.established_on, c.website_url,
                  c.website_verification, c.site_signals,
                  coalesce((c.raw->>'statement_count')::int, 0) as statements
             from companies c where c.id = $1""",
        company_id,
    )
    if row is None:
        return None

    contacts = await pool.fetch(
        """select kind, value, role, confidence
             from contacts where company_id = $1
            order by kind, confidence""",
        company_id,
    )
    award = await pool.fetchrow(
        """select title, buyer_name, amount, currency, publication_date
             from procurement_awards
            where winner_ico = $1
            order by publication_date desc
            limit 1""",
        row["ico"],
    )

    facts: dict = {
        "name": row["name"],
        "municipality": row["municipality"],
        "nace_code": row["nace_code"],
        "established_on": (
            row["established_on"].isoformat() if row["established_on"] else None
        ),
        "years_of_filed_statements": row["statements"],
        "website_url": row["website_url"],
        "website_verified_by": row["website_verification"],
        "contact_count": len(contacts),
        "contact_roles": sorted({c["role"] for c in contacts if c["role"]}),
    }
    signals = row["site_signals"] or {}
    for key in ("https", "footer_year", "tech_weak", "has_ads", "ads_uncertain"):
        if key in signals:
            facts[key] = signals[key]
    if award:
        facts["public_contract_won"] = {
            "title": award["title"],
            "buyer": award["buyer_name"],
            "amount": float(award["amount"]) if award["amount"] else None,
            "currency": award["currency"],
            "published": (
                award["publication_date"].isoformat()
                if award["publication_date"] else None
            ),
        }
    return facts


async def suggest_bullets(
    company_id: str, extra_context: str | None = None
) -> dict | None:
    """Two to four grounded talking points, plus an optional question inviting
    the caller's own observation. None when the company cannot be found."""
    facts = await _facts(company_id)
    if facts is None:
        return None

    user = "<source_data>\n" + json.dumps(facts, ensure_ascii=False, indent=2, default=str) + "\n</source_data>"
    if extra_context:
        user += "\n\n<extra_context>\n" + extra_context.strip() + "\n</extra_context>"

    result = await get_provider().generate_structured(
        role="fast",
        system=SYSTEM,
        user=user,
        schema=_BULLETS_SCHEMA,
        tool_name="report_bullets",
        tool_description="Report the call's talking points and an optional follow-up question.",
        max_tokens=768,
        strict=True,
    )
    return {
        "bullets": [b for b in result.get("bullets") or [] if b.strip()][:4],
        "follow_up_question": result.get("follow_up_question") or None,
    }

