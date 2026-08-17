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
import time
from typing import Literal, Protocol

from . import telemetry
from .config import get_settings

log = logging.getLogger("anfair.llm")

Role = Literal["draft", "fast"]

DEFAULT_MODELS: dict[str, dict[str, str]] = {
    "anthropic": {"draft": "claude-opus-4-8", "fast": "claude-haiku-4-5"},
    # gemini-2.5-flash and gemini-2.5-flash-lite both 404 on keys/projects
    # created from mid-2026 on ("no longer available to new users") — verified
    # live 2026-08-17 against a fresh key, where the API's own error message
    # points at gemini-3.6-flash / gemini-3.5-flash as the replacements. Of
    # the current generation, only gemini-3.7-flash, gemini-3.5-flash and
    # gemini-3.1-flash-lite accept thinking_budget=0 (verified live); the
    # newer gemini-3.6-flash and gemini-3.5-flash-lite 400 on a zero budget
    # the same way "-pro" models do, and burn their whole output budget on
    # invisible "thinking" tokens when left at the default, which makes them
    # unsuitable for these short, bounded, schema-constrained calls today.
    # gemini-3.1-flash-lite stays the fast-role default: cheap, deterministic
    # length, and already proven against the eval suite.
    "gemini": {"draft": "gemini-3.7-flash", "fast": "gemini-3.1-flash-lite"},
}

# When a model's daily free-tier quota runs out, the work still has to happen.
# Ordered alternates per role, tried in sequence; quality degrades before the
# product does. Only models verified to accept our config (thinking_budget=0,
# schema-constrained decoding) belong here — the *-latest aliases reject it,
# and so (as of 2026-08-17) do gemini-3.6-flash and gemini-3.5-flash-lite.
GEMINI_FALLBACKS: dict[str, list[str]] = {
    "draft": ["gemini-3.5-flash", "gemini-3.1-flash-lite"],
    "fast": ["gemini-3.7-flash"],
}


class LLMNotConfigured(Exception):
    """No provider selected or its API key is missing; routes 503 on this."""


# Structured calls are classification and verification: the same input must
# reach the same verdict every time, or a fact-checker becomes a coin flip.
# (Observed before this was set: one eval run gave two different verdicts on
# an identical draft across repeats.) Prose generation keeps the provider
# default, because a forced rewrite has to differ from the attempt it replaces.
STRUCTURED_TEMPERATURE = 0.0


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
        temperature: float | None = STRUCTURED_TEMPERATURE,
    ) -> dict: ...


class _BaseProvider:
    name = "unknown"

    def __init__(self, models: dict[str, str]):
        self._models = models

    def model_for(self, role: Role) -> str:
        return self._models[role]

    @staticmethod
    def _usage(response) -> tuple[int | None, int | None]:
        return None, None

    async def _record(
        self, *, role: Role, model: str, started: float,
        response=None, error: BaseException | None = None,
    ) -> None:
        """One telemetry row per provider attempt, so a call that succeeded
        only after two 429s is visible as two errors and one success rather
        than as one mysteriously slow request."""
        input_tokens, output_tokens = (
            self._usage(response) if response is not None else (None, None)
        )
        await telemetry.record(
            provider=self.name,
            model=model,
            role=role,
            latency_ms=int((time.perf_counter() - started) * 1000),
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            status="error" if error is not None else "ok",
            error=f"{type(error).__name__}: {error}" if error is not None else None,
        )


class AnthropicProvider(_BaseProvider):
    name = "anthropic"

    def __init__(self, api_key: str, models: dict[str, str]):
        super().__init__(models)
        from anthropic import AsyncAnthropic

        self._client = AsyncAnthropic(api_key=api_key)

    @staticmethod
    def _usage(response) -> tuple[int | None, int | None]:
        usage = getattr(response, "usage", None)
        if usage is None:
            return None, None
        return getattr(usage, "input_tokens", None), getattr(
            usage, "output_tokens", None
        )

    async def _create(self, *, role: Role, **kwargs):
        model = self.model_for(role)
        started = time.perf_counter()
        try:
            response = await self._client.messages.create(model=model, **kwargs)
        except BaseException as exc:
            await self._record(role=role, model=model, started=started, error=exc)
            raise
        await self._record(role=role, model=model, started=started, response=response)
        return response

    async def generate_text(self, *, role, system, user, max_tokens):
        response = await self._create(
            role=role,
            max_tokens=max_tokens,
            system=system,
            messages=[{"role": "user", "content": user}],
        )
        return "".join(
            block.text for block in response.content if block.type == "text"
        ).strip()

    async def generate_structured(
        self, *, role, system, user, schema, tool_name, tool_description,
        max_tokens, strict=False, temperature=STRUCTURED_TEMPERATURE,
    ):
        tool = {
            "name": tool_name,
            "description": tool_description,
            "input_schema": schema,
        }
        if strict:
            tool["strict"] = True
        if temperature is not None:
            kwargs = {"temperature": temperature}
        else:
            kwargs = {}
        response = await self._create(
            role=role,
            **kwargs,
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


class _RateLimiter:
    """Per-model minimum spacing between requests.

    Free-tier quotas are per minute per model (15 RPM on flash-lite, 10 on
    flash as of 2026-08), and they are enforced on arrival, not on average:
    a burst of four concurrent calls 429s even when the minute's budget is
    untouched. Backoff alone turns that into a retry storm where every waiter
    wakes at once and collides again, which is exactly what a 60-call eval
    run produced. Spacing requests at the source makes the limit a queue.

    Serialized per model behind a lock, so waiters proceed in arrival order.
    """

    def __init__(self, rpm_by_model: dict[str, int], default_rpm: int):
        self._rpm = rpm_by_model
        self._default = default_rpm
        self._locks: dict[str, asyncio.Lock] = {}
        self._next_free: dict[str, float] = {}

    def _interval(self, model: str) -> float:
        for prefix, rpm in self._rpm.items():
            if model.startswith(prefix):
                return 60.0 / rpm
        return 60.0 / self._default

    async def acquire(self, model: str) -> None:
        lock = self._locks.setdefault(model, asyncio.Lock())
        async with lock:
            loop = asyncio.get_running_loop()
            now = loop.time()
            earliest = self._next_free.get(model, 0.0)
            if earliest > now:
                await asyncio.sleep(earliest - now)
                now = loop.time()
            self._next_free[model] = now + self._interval(model)

    def penalize(self, model: str, retry_after: float) -> None:
        """A 429 means the server's accounting disagrees with ours (a shared
        project, a different window). Push the whole model's queue out."""
        loop = asyncio.get_running_loop()
        self._next_free[model] = max(
            self._next_free.get(model, 0.0), loop.time() + retry_after
        )


class GeminiProvider(_BaseProvider):
    """Free-tier RPM limits are single-digit to mid-teens per model, and a
    hunt can burst 25 leads x 2 calls at once. A per-model rate limiter paces
    requests to stay under the quota; 429 backoff remains as the safety net
    for when the server's accounting differs from ours."""

    _MAX_ATTEMPTS = 5
    # Deliberately below the published free-tier ceilings (15 RPM flash-lite,
    # 10 RPM flash): the quota window is not aligned to ours, so pacing at the
    # exact limit still collides at the boundary.
    _FREE_TIER_RPM = {
        "gemini-3.1-flash-lite": 12,
        "gemini-3.5-flash": 8,
        "gemini-3.7-flash": 8,
    }
    _DEFAULT_RPM = 8
    name = "gemini"

    @staticmethod
    def _usage(response) -> tuple[int | None, int | None]:
        usage = getattr(response, "usage_metadata", None)
        if usage is None:
            return None, None
        return (
            getattr(usage, "prompt_token_count", None),
            getattr(usage, "candidates_token_count", None),
        )

    def __init__(self, api_key: str, models: dict[str, str]):
        super().__init__(models)
        from google import genai

        self._client = genai.Client(api_key=api_key)
        self._gate = asyncio.Semaphore(2)
        self._limiter = _RateLimiter(self._FREE_TIER_RPM, self._DEFAULT_RPM)
        # model -> monotonic deadline until which its daily quota is spent.
        self._exhausted: dict[str, float] = {}

    def _candidates(self, role: Role) -> list[str]:
        """The role's model, then its fallbacks, minus any whose daily quota
        is known to be spent. Never returns empty: if everything is exhausted
        the primary is tried anyway, so the caller gets the provider's real
        error instead of a synthetic one."""
        ordered = [self.model_for(role), *GEMINI_FALLBACKS.get(role, [])]
        now = asyncio.get_running_loop().time()
        live = [m for m in ordered if self._exhausted.get(m, 0.0) <= now]
        return live or ordered[:1]

    @staticmethod
    def _is_daily_quota(exc) -> bool:
        """Per-minute throttling is worth waiting out; a spent daily quota is
        not, and the two arrive as the same 429. The quotaId distinguishes
        them (GenerateRequestsPerDay... vs ...PerMinute...)."""
        details = (getattr(exc, "details", None) or {}).get("error", {})
        for detail in details.get("details", []) or []:
            for violation in detail.get("violations", []) or []:
                if "PerDay" in (violation.get("quotaId") or ""):
                    return True
        return False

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

    @staticmethod
    def _retry_after(exc) -> float | None:
        """Gemini 429s carry the server's own RetryInfo; honoring it beats
        guessing with exponential backoff."""
        details = (getattr(exc, "details", None) or {}).get("error", {})
        for detail in details.get("details", []) or []:
            delay = detail.get("retryDelay")
            if isinstance(delay, str) and delay.endswith("s"):
                try:
                    return float(delay[:-1])
                except ValueError:
                    return None
        return None

    async def _generate(self, *, role: Role, user: str, config_for):
        """Try each live model for the role in turn; within a model, retry
        transient failures with backoff. `config_for(model)` builds the config
        because it depends on the model (thinking budget)."""
        import httpx
        from google.genai import errors

        candidates = self._candidates(role)
        for index, model in enumerate(candidates):
            last_of_chain = index == len(candidates) - 1
            config = config_for(model)
            delay = 2.0
            for attempt in range(1, self._MAX_ATTEMPTS + 1):
                started = time.perf_counter()
                try:
                    await self._limiter.acquire(model)
                    async with self._gate:
                        response = await self._client.aio.models.generate_content(
                            model=model, contents=user, config=config
                        )
                except httpx.TransportError as exc:
                    # A dropped connection is not a verdict. Without this the
                    # exception reaches step C, which reads any failure as
                    # "draft invalid" — so two network blips would demote a
                    # perfectly good lead to needs_manual_review and ship the
                    # flat template letter. Retry on the same terms as a 503.
                    await self._record(
                        role=role, model=model, started=started, error=exc
                    )
                    if attempt == self._MAX_ATTEMPTS:
                        if last_of_chain:
                            raise
                        break
                    sleep_for = delay + random.uniform(0, delay / 2)
                    log.warning(
                        "gemini transport error on %s (attempt %d/%d), "
                        "retrying in %.1fs: %s",
                        model, attempt, self._MAX_ATTEMPTS, sleep_for, exc,
                    )
                    await asyncio.sleep(sleep_for)
                    delay *= 2
                except errors.APIError as exc:
                    await self._record(
                        role=role, model=model, started=started, error=exc
                    )
                    if exc.code == 429 and self._is_daily_quota(exc):
                        # Waiting cannot help before the quota window rolls
                        # over; stop spending attempts on this model.
                        self._exhausted[model] = (
                            asyncio.get_running_loop().time() + 3600
                        )
                        log.warning(
                            "gemini daily quota spent on %s; %s",
                            model,
                            "no fallback left" if last_of_chain
                            else f"falling back to {candidates[index + 1]}",
                        )
                        break
                    if exc.code not in (429, 500, 503) or attempt == self._MAX_ATTEMPTS:
                        if last_of_chain:
                            raise
                        break
                    sleep_for = (
                        self._retry_after(exc) if exc.code == 429 else None
                    ) or delay + random.uniform(0, delay / 2)
                    if exc.code == 429:
                        # Hold the whole model's queue, not just this
                        # coroutine: every waiter would collide on wake.
                        self._limiter.penalize(model, sleep_for)
                    log.warning(
                        "gemini %s on %s (attempt %d/%d), retrying in %.1fs",
                        exc.code, model, attempt, self._MAX_ATTEMPTS, sleep_for,
                    )
                    await asyncio.sleep(sleep_for)
                    delay *= 2
                else:
                    await self._record(
                        role=role, model=model, started=started, response=response
                    )
                    return response
        raise RuntimeError(f"no gemini model available for role {role!r}")

    async def generate_text(self, *, role, system, user, max_tokens):
        response = await self._generate(
            role=role,
            user=user,
            config_for=lambda model: self._config(
                model=model, system=system, max_tokens=max_tokens
            ),
        )
        return (response.text or "").strip()

    async def generate_structured(
        self, *, role, system, user, schema, tool_name, tool_description,
        max_tokens, strict=False, temperature=STRUCTURED_TEMPERATURE,
    ):
        # Gemini constrains decoding to the schema directly; the tool name and
        # description exist only for the Anthropic adapter's forced tool call.
        extra = {} if temperature is None else {"temperature": temperature}
        response = await self._generate(
            role=role,
            user=user,
            config_for=lambda model: self._config(
                model=model,
                system=system,
                max_tokens=max_tokens,
                response_mime_type="application/json",
                response_json_schema=schema,
                **extra,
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
