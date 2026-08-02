"""Request identity: verify the Supabase JWT, resolve the caller's organization.

Local and hosted Supabase now issue ES256 tokens with a JWKS endpoint
(/auth/v1/.well-known/jwks.json); verification goes through PyJWKClient, which
caches keys and refreshes on unknown-kid. The legacy static HS256 secret is not
supported here on purpose: every environment this service targets exposes JWKS.
"""

from dataclasses import dataclass
from uuid import UUID

import jwt
from fastapi import Depends, HTTPException, Request

from .config import get_settings
from .db import get_pool

_jwk_client: jwt.PyJWKClient | None = None

# Clock tolerance for iat/exp. Without it, a token whose "issued at" is a
# fraction of a second ahead of this process's clock is rejected outright
# ("The token is not yet valid (iat)") — reproduced locally, where the auth
# server and the orchestrator share a machine, so any real deployment with
# separate hosts would see it far more often. 30s is the usual bound for
# tolerable NTP drift and costs nothing in security: an attacker cannot use
# a 30-second window they do not already have a valid signature for.
_CLOCK_LEEWAY_SECONDS = 30


def _get_jwk_client() -> jwt.PyJWKClient:
    global _jwk_client
    if _jwk_client is None:
        _jwk_client = jwt.PyJWKClient(get_settings().jwks_url, cache_keys=True)
    return _jwk_client


@dataclass(frozen=True)
class Identity:
    user_id: UUID
    org_id: UUID
    role: str  # org role: owner / admin / member


def _bearer_token(request: Request) -> str:
    header = request.headers.get("authorization", "")
    if not header.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="missing bearer token")
    return header[7:].strip()


async def get_identity(request: Request) -> Identity:
    token = _bearer_token(request)
    try:
        signing_key = _get_jwk_client().get_signing_key_from_jwt(token)
        claims = jwt.decode(
            token,
            signing_key.key,
            algorithms=["ES256"],
            audience="authenticated",
            leeway=_CLOCK_LEEWAY_SECONDS,
        )
    except jwt.PyJWTError as exc:
        raise HTTPException(status_code=401, detail=f"invalid token: {exc}") from exc

    user_id = UUID(claims["sub"])

    pool = await get_pool()
    row = await pool.fetchrow(
        "select org_id, role from organization_members where user_id = $1 limit 1",
        user_id,
    )
    if row is None:
        raise HTTPException(status_code=403, detail="no organization membership")

    return Identity(user_id=user_id, org_id=row["org_id"], role=row["role"])


# FastAPI dependency alias used by routes.
identity_dependency = Depends(get_identity)
