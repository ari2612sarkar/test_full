"""Application errors and the API's uniform error envelope.

Every error response has the shape::

    {"error": {"code": "<machine_code>", "message": "<human text>", ...extra}}

Provider response bodies, stack traces, and secrets are never included.
"""

from __future__ import annotations

import logging
from typing import Any

from django.core.exceptions import RequestDataTooBig
from django.http import JsonResponse
from rest_framework import exceptions as drf_exceptions
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler

logger = logging.getLogger(__name__)


class ApiError(Exception):
    """Base class for errors that map to a specific HTTP response."""

    status_code: int = status.HTTP_500_INTERNAL_SERVER_ERROR
    code: str = "internal_error"
    default_message: str = "An unexpected error occurred."

    def __init__(self, message: str | None = None, *, details: dict[str, Any] | None = None):
        self.message = message or self.default_message
        self.details = details or {}
        super().__init__(self.message)


class InvalidAnalysisRequest(ApiError):
    status_code = status.HTTP_400_BAD_REQUEST
    code = "invalid_request"
    default_message = "The request could not be processed."


class LocationNotFound(ApiError):
    status_code = status.HTTP_422_UNPROCESSABLE_ENTITY
    code = "location_not_found"
    default_message = "The location could not be found."


class NoRouteFound(ApiError):
    status_code = status.HTTP_422_UNPROCESSABLE_ENTITY
    code = "no_route_found"
    default_message = "No drivable truck route was found between these locations."


class RouteTooLong(ApiError):
    status_code = status.HTTP_422_UNPROCESSABLE_ENTITY
    code = "route_too_long"
    default_message = "The route is too long to analyse at this sampling interval."


class ProviderError(ApiError):
    """An upstream provider failed. ``provider`` is a display name, never a URL."""

    status_code = status.HTTP_502_BAD_GATEWAY
    code = "provider_error"
    default_message = "An external data provider returned an unexpected response."

    def __init__(
        self,
        provider: str,
        message: str | None = None,
        *,
        upstream_status: int | None = None,
        upstream_payload: Any = None,
    ):
        self.provider = provider
        self.upstream_status = upstream_status
        # Kept for server-side inspection by callers; never serialised to clients.
        self.upstream_payload = upstream_payload
        super().__init__(message, details={"provider": provider})


class ProviderUnavailable(ProviderError):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    code = "provider_unavailable"
    default_message = "An external data provider is currently unavailable. Please retry shortly."


class ProviderTimeout(ProviderError):
    status_code = status.HTTP_504_GATEWAY_TIMEOUT
    code = "provider_timeout"
    default_message = "An external data provider did not respond in time. Please retry."


class ProviderRateLimited(ProviderError):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    code = "provider_rate_limited"
    default_message = "An external data provider is rate limiting requests. Please retry later."


class ProviderRejectedRequest(ProviderError):
    """Non-retryable 4xx from an upstream provider."""

    code = "provider_rejected_request"
    default_message = "An external data provider rejected the request."


class ProviderNotConfigured(ApiError):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    code = "provider_not_configured"
    default_message = "A required external provider is not configured on the server."


def _envelope(code: str, message: str, **extra: Any) -> dict[str, Any]:
    return {"error": {"code": code, "message": message, **extra}}


def api_exception_handler(exc: Exception, context: dict[str, Any]) -> Response | None:
    """DRF exception handler producing the uniform error envelope."""

    if isinstance(exc, ApiError):
        if isinstance(exc, ProviderError):
            logger.warning(
                "Provider failure: provider=%s code=%s upstream_status=%s",
                exc.provider,
                exc.code,
                exc.upstream_status,
            )
        return Response(_envelope(exc.code, exc.message, **exc.details), status=exc.status_code)

    if isinstance(exc, RequestDataTooBig):
        return Response(
            _envelope("payload_too_large", "The request body is too large."),
            status=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
        )

    if isinstance(exc, drf_exceptions.ValidationError):
        return Response(
            _envelope("validation_error", "Some fields are invalid.", fields=exc.detail),
            status=status.HTTP_400_BAD_REQUEST,
        )

    if isinstance(exc, drf_exceptions.ParseError):
        # The parser's own message names internal details (offsets, decoder text).
        return Response(
            _envelope("parse_error", "The request body must be valid JSON."),
            status=status.HTTP_400_BAD_REQUEST,
        )

    if isinstance(exc, drf_exceptions.Throttled):
        response = Response(
            _envelope(
                "rate_limited",
                "Too many analysis requests. Please wait before trying again.",
                retry_after_seconds=exc.wait and int(exc.wait),
            ),
            status=status.HTTP_429_TOO_MANY_REQUESTS,
        )
        if exc.wait:
            response["Retry-After"] = str(int(exc.wait))
        return response

    response = drf_exception_handler(exc, context)
    if response is not None:
        detail = response.data.get("detail") if isinstance(response.data, dict) else None
        code = getattr(detail, "code", None) or "request_error"
        response.data = _envelope(str(code), str(detail or "The request could not be processed."))
        return response

    logger.exception("Unhandled error while processing %s", context.get("view"))
    return Response(
        _envelope(ApiError.code, ApiError.default_message),
        status=status.HTTP_500_INTERNAL_SERVER_ERROR,
    )


def json_not_found(request: Any, exception: Exception | None = None) -> JsonResponse:
    """Django-level 404 (unknown URL) in the same envelope as API errors."""
    return JsonResponse(_envelope("not_found", "The requested resource does not exist."), status=404)


def json_server_error(request: Any) -> JsonResponse:
    """Django-level 500 outside DRF views; details are logged, never returned."""
    return JsonResponse(_envelope("internal_error", "An unexpected error occurred."), status=500)
