"""Best-effort recording of every model call.

The LLM port is the one place every call passes through, but it has no idea
which organization or lead it is working for. Threading that context through
five call signatures would couple the port to the domain; a contextvar set at
the two real boundaries (an API request, a worker job) keeps the port clean
and the attribution correct even across awaits.

Nothing here may raise into a paid code path: a telemetry failure costs an
observability row, while a raised exception would cost the user their draft.
"""

import contextvars
import logging
from dataclasses import dataclass

from .db import get_pool

log = logging.getLogger("anfair.telemetry")


@dataclass(frozen=True)
class CallContext:
    org_id: object | None = None
    lead_id: object | None = None
    purpose: str = "unknown"


_context: contextvars.ContextVar[CallContext] = contextvars.ContextVar(
    "anfair_llm_context", default=CallContext()
)


def current() -> CallContext:
    return _context.get()


def bind(*, org_id=None, lead_id=None, purpose: str):
    """Set the attribution for calls made from here on in this task. Returns
    the token so a caller can restore, though in practice each request and
    each job runs in its own context and never needs to."""
    return _context.set(
        CallContext(org_id=org_id, lead_id=lead_id, purpose=purpose)
    )


def bind_purpose(purpose: str):
    """Narrow the purpose while keeping the org/lead attribution already in
    scope — one /draft request makes two differently-purposed calls."""
    ctx = current()
    return _context.set(
        CallContext(org_id=ctx.org_id, lead_id=ctx.lead_id, purpose=purpose)
    )


def reset(token) -> None:
    _context.reset(token)


async def record(
    *,
    provider: str,
    model: str,
    role: str,
    latency_ms: int,
    input_tokens: int | None,
    output_tokens: int | None,
    status: str,
    error: str | None = None,
) -> None:
    ctx = current()
    try:
        pool = await get_pool()
        await pool.execute(
            """insert into llm_calls
                 (org_id, lead_id, purpose, role, provider, model,
                  input_tokens, output_tokens, latency_ms, status, error)
               values ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11)""",
            ctx.org_id, ctx.lead_id, ctx.purpose, role, provider, model,
            input_tokens, output_tokens, latency_ms, status,
            error[:2000] if error else None,
        )
    except Exception:
        log.debug("llm telemetry write failed", exc_info=True)
