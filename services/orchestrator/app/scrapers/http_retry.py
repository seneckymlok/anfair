"""Retry for the government registry APIs the scrapers depend on.

These endpoints (statistics.sk RPO, registeruz.sk, ares.gov.cz) time out and
502 often enough that a single attempt is not a fair test of whether a company
exists. Because a scrape job is paid for before it runs, a transient timeout
does not merely retry silently: it fails the job, refunds the credit, and
shows the user a check that could not be completed. Retrying transient network
faults is the difference between "the registry was briefly slow" and "this
company has no registry record".

httpx's transport-level `retries` only covers connection establishment, not a
read timeout after the connection is up, which is the failure actually
observed. This wraps the whole request instead.
"""

import asyncio
import logging
import random

import httpx

log = logging.getLogger("anfair.scrapers.http")

_ATTEMPTS = 3
_BASE_DELAY = 1.0
# 5xx and 429 are the server asking for patience. A 404 is an answer.
_RETRY_STATUS = (429, 500, 502, 503, 504)


async def get_with_retry(
    client: httpx.AsyncClient, url: str, **kwargs
) -> httpx.Response:
    """GET with bounded retries on transient transport errors and 5xx. Returns
    the last response for non-retryable statuses; callers keep their own
    status handling."""
    last_exc: Exception | None = None
    for attempt in range(1, _ATTEMPTS + 1):
        try:
            response = await client.get(url, **kwargs)
        except (httpx.TimeoutException, httpx.TransportError) as exc:
            last_exc = exc
            if attempt == _ATTEMPTS:
                raise
        else:
            if response.status_code not in _RETRY_STATUS or attempt == _ATTEMPTS:
                return response
            last_exc = None
            log.info(
                "%s returned %s (attempt %d/%d), retrying",
                url, response.status_code, attempt, _ATTEMPTS,
            )
        delay = _BASE_DELAY * (2 ** (attempt - 1))
        if last_exc is not None:
            log.info(
                "%s failed with %s (attempt %d/%d), retrying in %.1fs",
                url, type(last_exc).__name__, attempt, _ATTEMPTS, delay,
            )
        await asyncio.sleep(delay + random.uniform(0, delay / 2))
    raise AssertionError("unreachable")  # pragma: no cover
