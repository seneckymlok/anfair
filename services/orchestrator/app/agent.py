"""The Orchestrator Agent from docs/DYNAMIC_LENSES.md.

Classification and routing only: it turns a natural-language prompt into a
structured LensRequest via a forced tool call on claude-haiku-4-5. It never
looks up facts and never drafts anything, which is what keeps hallucination
risk out of this step entirely.
"""

from typing import Literal

from anthropic import AsyncAnthropic
from pydantic import BaseModel, Field

from .config import get_settings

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
            "SK NACE code prefixes (2-5 digits) matching the industries the "
            "prompt names, e.g. e-commerce/e-shops -> ['4791'], software/IT -> "
            "['62'], logistics -> ['49','52'], real estate -> ['68'], "
            "restaurants -> ['56'], construction -> ['41','42','43']. Empty "
            "list means any industry."
        ),
    )
    target_count: int = Field(
        default=10, ge=1, le=25,
        description="How many companies to hunt; from the prompt ('top 20') or 10.",
    )


ORCHESTRATOR_SYSTEM = """You classify a lead-generation request into a structured spec.
You do not look up any facts and you do not draft anything. You only choose values from the
enums and signal names given to you. If the user's request doesn't clearly map to a known
persona, choose "custom" and put their intent into industry_keywords. If no region is stated,
default to "SK". Translate any named industry into NACE code prefixes; if the
user gives a number of companies, use it (cap 25)."""


class AgentNotConfigured(Exception):
    """Raised when no Anthropic API key is configured; routes turn this into a 503."""


async def resolve_lens_request(prompt: str) -> LensRequest:
    settings = get_settings()
    if not settings.anthropic_api_key:
        raise AgentNotConfigured()

    client = AsyncAnthropic(api_key=settings.anthropic_api_key)
    result = await client.messages.create(
        model="claude-haiku-4-5",
        max_tokens=512,
        system=ORCHESTRATOR_SYSTEM,
        messages=[{"role": "user", "content": prompt}],
        tools=[
            {
                "name": "resolve_lens",
                "description": "Return the structured lens request for this prompt.",
                "input_schema": LensRequest.model_json_schema(),
            }
        ],
        tool_choice={"type": "tool", "name": "resolve_lens"},
    )
    tool_use = next(block for block in result.content if block.type == "tool_use")
    return LensRequest.model_validate(tool_use.input)
