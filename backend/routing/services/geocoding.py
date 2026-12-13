"""Origin/destination geocoding.

The default implementation uses the public OpenStreetMap Nominatim service.
Its usage policy requires an identifying User-Agent, at most one request per
second, and client-side caching of results; all three are enforced here.
Users may also enter raw ``lat, lon`` coordinates, which bypass geocoding.
"""

from __future__ import annotations

import hashlib
import re
import threading
import time
from dataclasses import dataclass
from typing import Protocol

from django.conf import settings
from django.core.cache import cache

from routing.exceptions import LocationNotFound, ProviderError, ProviderNotConfigured
from routing.services.geo import is_valid_coordinate
from routing.services.http import request_json, shared_client

_COORDINATE_INPUT = re.compile(r"^\s*(-?\d{1,2}(?:\.\d+)?)\s*,\s*(-?\d{1,3}(?:\.\d+)?)\s*$")


@dataclass(frozen=True)
class GeocodedPlace:
    query: str
    label: str
    lat: float
    lon: float


class Geocoder(Protocol):
    name: str
    attribution: str

    def geocode(self, query: str, *, field: str) -> GeocodedPlace: ...


def parse_coordinate_input(query: str) -> GeocodedPlace | None:
    """Accept ``"41.8781, -87.6298"`` style input as an exact location."""

    match = _COORDINATE_INPUT.match(query)
    if not match:
        return None
    lat, lon = float(match.group(1)), float(match.group(2))
    if not is_valid_coordinate(lat, lon):
        return None
    return GeocodedPlace(query=query, label=f"{lat:.5f}, {lon:.5f}", lat=lat, lon=lon)


class NominatimGeocoder:
    name = "nominatim"
    attribution = "Geocoding © OpenStreetMap contributors (Nominatim)"
    MIN_INTERVAL_SECONDS = 1.0

    _lock = threading.Lock()
    _last_request_at = 0.0

    def __init__(self, base_url: str | None = None) -> None:
        self.base_url = (base_url or settings.NOMINATIM_BASE_URL).rstrip("/")
        self._client = shared_client("nominatim", read_timeout=10.0)

    def geocode(self, query: str, *, field: str) -> GeocodedPlace:
        direct = parse_coordinate_input(query)
        if direct:
            return direct

        normalized = " ".join(query.lower().split())
        cache_key = "geocode:v1:nominatim:" + hashlib.sha256(normalized.encode()).hexdigest()
        cached = cache.get(cache_key)
        if cached is not None:
            return GeocodedPlace(query=query, label=cached[0], lat=cached[1], lon=cached[2])

        results = self._search(query)
        place = self._first_valid(results)
        if place is None:
            raise LocationNotFound(
                f"We couldn't find “{query}”. Try a city and state, a full address, or 'lat, lon'.",
                details={"field": field},
            )
        label, lat, lon = place
        cache.set(cache_key, (label, lat, lon), settings.GEOCODE_CACHE_TTL_SECONDS)
        return GeocodedPlace(query=query, label=label, lat=lat, lon=lon)

    def _search(self, query: str) -> list:
        # Serialise calls process-wide to respect the 1 request/second policy.
        with self._lock:
            wait = self.MIN_INTERVAL_SECONDS - (time.monotonic() - NominatimGeocoder._last_request_at)
            if wait > 0:
                time.sleep(wait)
            try:
                payload = request_json(
                    self._client,
                    "GET",
                    f"{self.base_url}/search",
                    provider="Nominatim geocoding",
                    params={"q": query, "format": "jsonv2", "limit": 1, "addressdetails": 1},
                )
            finally:
                NominatimGeocoder._last_request_at = time.monotonic()
        if not isinstance(payload, list):
            raise ProviderError("Nominatim geocoding")
        return payload

    @staticmethod
    def _first_valid(results: list) -> tuple[str, float, float] | None:
        for item in results:
            try:
                lat, lon = float(item["lat"]), float(item["lon"])
            except (KeyError, TypeError, ValueError):
                continue
            if not is_valid_coordinate(lat, lon):
                continue
            return _short_label(item), lat, lon
        return None


def _short_label(item: dict) -> str:
    """Build a compact label such as ``"Chicago, IL, US"`` or ``"Lyon, Auvergne-Rhône-Alpes, FR"``."""

    address = item.get("address") or {}
    name = item.get("name") or ""
    country = (address.get("country_code") or "").upper()
    region = address.get("state") or address.get("county") or address.get("region")
    subdivision = address.get("ISO3166-2-lvl4") or ""
    if country == "US" and subdivision.startswith("US-"):
        region = subdivision[3:]  # USPS-style state code
    parts = [part for part in (name, region, country) if part]
    if name and len(parts) >= 2:
        return ", ".join(parts)
    return item.get("display_name") or name or "Unnamed location"


def get_geocoder() -> Geocoder:
    provider = settings.GEOCODING_PROVIDER
    if provider == "nominatim":
        return NominatimGeocoder()
    raise ProviderNotConfigured(f"Unsupported geocoding provider '{provider}'.")
