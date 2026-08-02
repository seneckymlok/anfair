"""One thin port for every model call the orchestrator makes.

Two adapters: Gemini (google-genai) and Claude (anthropic). Which one runs is
decided by ANFAIR_LLM_PROVIDER, or — when that is unset — by whichever API key
is present (Gemini wins a tie). Call sites never name a concrete model; they
ask for a role:

  "draft" — the bounded writing task in the RAG chain (Step B).
  "fast"  — classification and validation (Orchestrator Agent, Step C).

The port is deliberately two methods, because every LLM call in this codebase
is one of two shapes: free text from a system+user pair, or a JSON document
forced to match a schema. Keeping the surface that small — not a framework —
is what makes providers swappable without touching agent.py or rag.py.
"""

import asyncio
import json
import logging
import random
from typing import Literal, Protocol

from .config import get_settings

log = logging.getLogger("anfair.llm")

Role = Literal["draft", "fast"]

DEFAULT_MODELS: dict[str, dict[str, str]] = {
    "anthropic": {"draft": "claude-opus-4-8", "fast": "claude-haiku-4-5"},
    # 2.5-era models 404 for API keys created after mid-2026 ("no longer
    # available to new users"); these are the current pinned equivalents.
    "gemini": {"draft": "gemini-3.5-flash", "fast": "gemini-3.1-flash-lite"},
}


class LLMNotConfigured(Exception):
    """No provider selected or its API key is missing; routes 503 on this."""


class LLMProvider(Protocol):
    def model_for(self, role: Role) -> str: ...

    async def generate_text(
        self, *, role: Role, system: str, user: str, max_tokens: int
    ) -> str: ...

    async def generate_structured(
        self,
        *,
        role: Role,
        system: str,
        user: str,
        schema: dict,
        tool_name: str,
        tool_description: str,
        max_tokens: int,
        strict: bool = False,
    ) -> dict: ...


class _BaseProvider:
    def __init__(self, models: dict[str, str]):
        self._models = models

    def model_for(self, role: Role) -> str:
        return self._models[role]


class AnthropicProvider(_BaseProvider):
    def __init__(self, api_key: str, models: dict[str, str]):
        super().__init__(models)
        from anthropic import AsyncAnthropic

        self._client = AsyncAnthropic(api_key=api_key)

    async def generate_text(self, *, role, system, user, max_tokens):
        response = await self._client.messages.create(
            model=self.model_for(role),
            max_tokens=max_tokens,
            system=system,
            messages=[{"role": "user", "content": user}],
        )
        return "".join(
            block.text for block in response.content if block.type == "text"
        ).strip()

    async def generate_structured(
        self, *, role, system, user, schema, tool_name, tool_description,
        max_tokens, strict=False,
    ):
        tool = {
            "name": tool_name,
            "description": tool_description,
            "input_schema": schema,
        }
        if strict:
            tool["strict"] = True
        response = await self._client.messages.create(
            model=self.model_for(role),
            max_tokens=max_tokens,
            system=system,
            messages=[{"role": "user", "content": user}],
            tools=[tool],
            tool_choice={"type": "tool", "name": tool_name},
        )
        tool_use = next(
            block for block in response.content if block.type == "tool_use"
        )
        return dict(tool_use.input)


class GeminiProvider(_BaseProvider):
    """Free-tier RPM limits are single-digit for the flash models, and a hunt
    can burst 25 leads x 2 calls at once. The semaphore plus 429 backoff turns
    that burst into a slow queue instead of a failure."""

    _MAX_ATTEMPTS = 5

    def __init__(self, api_key: str, models: dict[str, str]):
        super().__init__(models)
        from google import genai

        self._client = genai.Client(api_key=api_key)
        self._gate = asyncio.Semaphore(2)

    def _config(self, *, model: str, system: str, max_tokens: int, **extra):
        from google.genai import types

        kwargs: dict = {
            "system_instruction": system,
            "max_output_tokens": max_tokens,
            **extra,
        }
        # 2.5 flash models spend "thinking" tokens out of max_output_tokens by
        # default, which can leave a short bounded call with no visible text at
        # all. These are classification/short-writing tasks; turn it off. Pro
        # models refuse a zero budget, so only the non-pro defaults get it.
        if "-pro" not in model:
            kwargs["thinking_config"] = types.ThinkingConfig(thinking_budget=0)
        return types.GenerateContentConfig(**kwargs)

    async def _generate(self, *, model: str, user: str, config):
        from google.genai import errors

        delay = 2.0
        for attempt in range(1, self._MAX_ATTEMPTS + 1):
            try:
                async with self._gate:
                    return await self._client.aio.models.generate_content(
                        model=model, contents=user, config=config
                    )
            except errors.APIError as exc:
                retryable = exc.code in (429, 500, 503)
                if not retryable or attempt == self._MAX_ATTEMPTS:
                    raise
                sleep_for = delay + random.uniform(0, delay / 2)
                log.warning(
                    "gemini %s on %s (attempt %d/%d), retrying in %.1fs",
                    exc.code, model, attempt, self._MAX_ATTEMPTS, sleep_for,
                )
                await asyncio.sleep(sleep_for)
                delay *= 2

    async def generate_text(self, *, role, system, user, max_tokens):
        model = self.model_for(role)
        response = await self._generate(
            model=model,
            user=user,
            config=self._config(model=model, system=system, max_tokens=max_tokens),
        )
        return (response.text or "").strip()

    async def generate_structured(
        self, *, role, system, user, schema, tool_name, tool_description,
        max_tokens, strict=False,
    ):
        # Gemini constrains decoding to the schema directly; the tool name and
        # description exist only for the Anthropic adapter's forced tool call.
        model = self.model_for(role)
        response = await self._generate(
            model=model,
            user=user,
            config=self._config(
                model=model,
                system=system,
                max_tokens=max_tokens,
                response_mime_type="application/json",
                response_json_schema=schema,
            ),
        )
        return json.loads(response.text)


_provider: LLMProvider | None = None


def _resolve_provider_name(settings) -> str | None:
    return settings.llm_provider or (
        "gemini"
        if settings.gemini_api_key
        else "anthropic"
        if settings.anthropic_api_key
        else None
    )


def model_name(role: Role) -> str:
    """The model a role resolves to under current settings. Never raises —
    it exists for persistence labels (drafts.model), which must be writable
    even when the steps around them are stubbed out in tests."""
    settings = get_settings()
    if role == "draft" and settings.llm_draft_model:
        return settings.llm_draft_model
    if role == "fast" and settings.llm_fast_model:
        return settings.llm_fast_model
    name = _resolve_provider_name(settings)
    if name is None:
        return "unconfigured"
    return DEFAULT_MODELS[name][role]


def get_provider() -> LLMProvider:
    global _provider
    if _provider is not None:
        return _provider

    settings = get_settings()
    name = _resolve_provider_name(settings)
    if name is None:
        raise LLMNotConfigured()

    models = dict(DEFAULT_MODELS[name])
    if settings.llm_draft_model:
        models["draft"] = settings.llm_draft_model
    if settings.llm_fast_model:
        models["fast"] = settings.llm_fast_model

    if name == "gemini":
        if not settings.gemini_api_key:
            raise LLMNotConfigured()
        _provider = GeminiProvider(settings.gemini_api_key, models)
    elif name == "anthropic":
        if not settings.anthropic_api_key:
            raise LLMNotConfigured()
        _provider = AnthropicProvider(settings.anthropic_api_key, models)
    else:
        raise LLMNotConfigured()
    return _provider
