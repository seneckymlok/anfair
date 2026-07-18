"""The credit middleware from docs/BILLING.md.

The service connects to Postgres with service-level access, so inside
deduct_credits/refund_credits auth.uid() is null and the SQL-side membership
check is skipped — by design for trusted backend code. The trust obligation
that replaces it lives here: the org charged is always the one resolved from
the caller's *verified JWT* (Identity.org_id), never a client-supplied value.
"""

import asyncpg
from fastapi import Depends, HTTPException

from .auth import Identity, get_identity
from .db import get_pool


class InsufficientCredits(Exception):
    pass


async def deduct(org_id, action_key: str, ref_type: str | None = None, ref_id=None) -> int:
    """Deduct one action's cost; returns the new balance."""
    pool = await get_pool()
    try:
        return await pool.fetchval(
            "select public.deduct_credits($1, $2, $3, $4)",
            org_id, action_key, ref_type, ref_id,
        )
    except asyncpg.RaiseError as exc:
        if "insufficient_credits" in str(exc):
            raise InsufficientCredits(action_key) from exc
        raise


async def refund(org_id, action_key: str, ref_type: str | None = None, ref_id=None) -> int:
    pool = await get_pool()
    return await pool.fetchval(
        "select public.refund_credits($1, $2, $3, $4)",
        org_id, action_key, ref_type, ref_id,
    )


def require_credits(action_key: str):
    """Route dependency: verify identity, then atomically deduct this route's
    cost from the caller's org before the handler runs. 402 when the wallet
    can't cover it. Handlers that fail after this point are responsible for
    refunding (the worker does this per job)."""

    async def dependency(identity: Identity = Depends(get_identity)) -> Identity:
        try:
            await deduct(identity.org_id, action_key)
        except InsufficientCredits:
            raise HTTPException(
                status_code=402,
                detail={
                    "error": "insufficient_credits",
                    "action": action_key,
                    "message": "Your organization is out of Hunter Credits.",
                },
            )
        return identity

    return dependency
