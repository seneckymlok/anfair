"""The Orchestrator Agent from docs/DYNAMIC_LENSES.md.

Classification and routing only: it turns a natural-language prompt into a
structured LensRequest via a schema-forced call on the provider's "fast"
model (see llm.py). It never looks up facts and never drafts anything, which
is what keeps hallucination risk out of this step entirely.
"""

from typing import Literal

from pydantic import BaseModel, Field

from .llm import get_provider

Persona = Literal[
    "web_agency",
    "performance_marketer",
    "headhunter",
    "b2b_real_estate",
    "saas_sales",
    "custom",
]


class LensRequest(BaseModel):
    persona: Persona = Field(description="The persona this request serves.")
    region: str = Field(description="ISO country code the search targets, e.g. SK or CZ.")
    industry_keywords: list[str] = Field(
        default_factory=list,
        description="Industry or intent keywords lifted from the prompt.",
    )
    required_signals: list[str] = Field(
        default_factory=list,
        description=(
            "Signals the user actually asked for, from: financial_growth, "
            "ad_spend, tech_failure."
        ),
    )
    nace_prefixes: list[str] = Field(
        default_factory=list,
        description=(
            "SK NACE code prefixes matching the industries the prompt names. "
            "Use the MOST SPECIFIC code the words justify, because a short "
            "prefix sweeps in neighbouring trades: '68' covers landlords "
            "(6820) and property managers (6832) as well as agencies, so a "
            "prompt about realitná kancelária/agentúra means ['6831'] and "
            "nothing wider. Examples: e-shop/e-commerce -> ['4791'], "
            "software/IT -> ['62'], realitná agentúra -> ['6831'], prenájom "
            "nehnuteľností -> ['6820'], účtovníctvo -> ['6920'], reklamná "
            "agentúra -> ['7311'], logistika -> ['49','52'], reštaurácie -> "
            "['56'], stavebníctvo -> ['41','42','43'], autoservis -> ['4520']. "
            "Broaden to a 2-digit prefix only when the prompt itself is broad "
            "('firmy v doprave'). Empty list means any industry."
        ),
    )
    target_count: int = Field(
        default=10, ge=1, le=25,
        description="How many companies to hunt; from the prompt ('top 20') or 10.",
    )


ORCHESTRATOR_SYSTEM = """You classify a lead-generation request into a structured spec.
You do not look up any facts and you do not draft anything. You only choose values from the
enums and signal names given to you.

persona means WHO IS HUNTING — the trade of the user running this search — never the kind of
company being hunted. A prompt about targets' weak/slow/outdated websites, ads, ad spend,
conversions, or revenue growth is a "performance_marketer" (or "web_agency" when the work named
is web design/redesign itself). Recruiting or hiring intent -> "headhunter". Selling software
to the targets -> "saas_sales". Property -> "b2b_real_estate". When no persona is clearly
signalled but the prompt cares about targets' growth, marketing, or website quality, prefer
"performance_marketer"; use "custom" only when nothing plausibly fits.

If no region is stated, default to "SK". Translate any named industry into NACE code prefixes;
if the user gives a number of companies, use it (cap 25)."""


async def resolve_lens_request(prompt: str) -> LensRequest:
    result = await get_provider().generate_structured(
        role="fast",
        system=ORCHESTRATOR_SYSTEM,
        user=prompt,
        schema=LensRequest.model_json_schema(),
        tool_name="resolve_lens",
        tool_description="Return the structured lens request for this prompt.",
        max_tokens=512,
    )
    return LensRequest.model_validate(result)
