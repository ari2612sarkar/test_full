"""Shared HTTP plumbing for external providers.

Centralises timeouts, bounded retries with exponential backoff, rate-limit
handling, and translation of transport failures into ``ProviderError``
subclasses so provider adapters stay focused on their own payloads.
"""

from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass
from typing import Any

import httpx
from django.conf import settings

from routing.exceptions import (
    ProviderError,
    ProviderRateLimited,
    ProviderRejectedRequest,
    ProviderTimeout,
    ProviderUnavailable,
)

logger = logging.getLogger(__name__)

# Statuses worth retrying: rate limiting and transient upstream failures.
RETRYABLE_STATUSES = frozenset({429, 500, 502, 503, 504})


@dataclass(frozen=True)
class RetryPolicy:
    attempts: int = 3
    backoff_seconds: float = 0.6
    max_retry_after_seconds: float = 4.0


DEFAULT_RETRY_POLICY = RetryPolicy()


def build_client(*, connect_timeout: float = 5.0, read_timeout: float = 20.0) -> httpx.Client:
    """Create a pooled client with explicit timeouts and an identifying User-Agent."""

    return httpx.Client(
        timeout=httpx.Timeout(read_timeout, connect=connect_timeout),
        headers={"User-Agent": settings.PROVIDER_USER_AGENT, "Accept": "application/json"},
        follow_redirects=False,
    )


_clients: dict[str, httpx.Client] = {}
_clients_lock = threading.Lock()


def shared_client(name: str, *, connect_timeout: float = 5.0, read_timeout: float = 20.0) -> httpx.Client:
    """Return a process-wide pooled client for one provider (created lazily)."""

    with _clients_lock:
        client = _clients.get(name)
        if client is None or client.is_closed:
            client = build_client(connect_timeout=connect_timeout, read_timeout=read_timeout)
            _clients[name] = client
        return client


def _retry_after_seconds(response: httpx.Response, policy: RetryPolicy) -> float | None:
    raw = response.headers.get("Retry-After")
    if raw is None:
        return None
    try:
        return min(max(float(raw), 0.0), policy.max_retry_after_seconds)
    except ValueError:
        return None


def request_json(
    client: httpx.Client,
    method: str,
    url: str,
    *,
    provider: str,
    params: dict[str, Any] | None = None,
    json: Any = None,
    policy: RetryPolicy = DEFAULT_RETRY_POLICY,
) -> Any:
    """Perform a request and return decoded JSON.

    Retries timeouts, connection errors, 429 and 5xx responses with backoff.
    Other 4xx responses raise ``ProviderRejectedRequest`` immediately with the
    decoded body attached (for adapter-specific interpretation, not clients).
    """

    last_error: ProviderError | None = None
    for attempt in range(1, policy.attempts + 1):
        delay = policy.backoff_seconds * (2 ** (attempt - 1))
        try:
            response = client.request(method, url, params=params, json=json)
        except httpx.TimeoutException:
            last_error = ProviderTimeout(provider)
        except httpx.TransportError:
            last_error = ProviderUnavailable(provider)
        else:
            if response.status_code < 400:
                try:
                    return response.json()
                except ValueError as exc:
                    raise ProviderError(provider, upstream_status=response.status_code) from exc

            payload = _safe_json(response)
            if response.status_code == 429:
                last_error = ProviderRateLimited(provider, upstream_status=429, upstream_payload=payload)
                delay = _retry_after_seconds(response, policy) or delay
            elif response.status_code in RETRYABLE_STATUSES:
                last_error = ProviderUnavailable(
                    provider, upstream_status=response.status_code, upstream_payload=payload
                )
            else:
                raise ProviderRejectedRequest(
                    provider, upstream_status=response.status_code, upstream_payload=payload
                )

        if attempt < policy.attempts:
            logger.info(
                "Retrying %s request (attempt %d/%d) after %s",
                provider,
                attempt + 1,
                policy.attempts,
                type(last_error).__name__,
            )
            time.sleep(delay)

    assert last_error is not None
    raise last_error


def _safe_json(response: httpx.Response) -> Any:
    try:
        return response.json()
    except ValueError:
        return None
