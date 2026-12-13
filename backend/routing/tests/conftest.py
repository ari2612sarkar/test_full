from __future__ import annotations

import pytest
from django.core.cache import cache

from routing.services import http as http_module
from routing.services.geocoding import NominatimGeocoder


@pytest.fixture(autouse=True)
def _isolate(monkeypatch):
    """Fresh cache, no real sleeping in retry/backoff or the Nominatim rate limiter."""

    cache.clear()
    monkeypatch.setattr(http_module.time, "sleep", lambda _seconds: None)
    monkeypatch.setattr("routing.services.geocoding.time.sleep", lambda _seconds: None)
    NominatimGeocoder._last_request_at = 0.0
    yield
    cache.clear()
