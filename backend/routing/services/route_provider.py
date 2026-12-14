"""Routing provider adapters.

Each adapter returns provider-native alternatives normalised to
``ProviderRoute``: a full-resolution ``(lat, lon)`` polyline plus the elapsed
travel time at every vertex. The elapsed-time profile is built from the
provider's own per-maneuver (Valhalla) or per-segment (OSRM) durations, so
checkpoint ETAs reflect slower urban stretches and faster highway stretches
instead of assuming a constant average speed.

Alternatives are never synthesised: if a provider returns fewer routes than
requested, the analysis reports the real count.
"""

from __future__ import annotations

import hashlib
import logging
import math
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Protocol

from django.conf import settings
from django.core.cache import cache

from routing.exceptions import (
    NoRouteFound,
    ProviderError,
    ProviderNotConfigured,
    ProviderRejectedRequest,
    RouteTooLong,
)
from routing.services.geo import LatLon, decode_polyline, is_valid_coordinate, segment_lengths_m
from routing.services.http import request_json, shared_client

logger = logging.getLogger(__name__)

REQUESTED_ROUTE_COUNT = 3


@dataclass(frozen=True)
class ProviderRoute:
    coordinates: tuple[LatLon, ...]
    # Elapsed seconds from departure at each vertex (same length as coordinates).
    elapsed_seconds: tuple[float, ...]
    distance_m: float
    duration_s: float
    via: str | None = None


class RouteProvider(Protocol):
    name: str
    display_name: str
    profile: str
    attribution: str

    def fetch_routes(self, origin: LatLon, destination: LatLon) -> list[ProviderRoute]: ...


def build_route(
    coordinates: Sequence[LatLon],
    segment_durations: Sequence[float] | None,
    distance_m: float,
    duration_s: float,
    via: str | None = None,
) -> ProviderRoute:
    """Validate a provider route and build its elapsed-time profile.

    ``segment_durations`` holds one duration per geometry segment. When it is
    missing or unusable, time is distributed in proportion to distance — an
    explicitly documented approximation that assumes constant speed.
    Raises ``ValueError`` for malformed routes.
    """

    coords = [(float(lat), float(lon)) for lat, lon in coordinates]
    if len(coords) < 2:
        raise ValueError("Route geometry needs at least two coordinates")
    if not all(is_valid_coordinate(lat, lon) for lat, lon in coords):
        raise ValueError("Route geometry contains invalid coordinates")
    if not (math.isfinite(distance_m) and distance_m > 0):
        raise ValueError("Route distance must be positive")
    if not (math.isfinite(duration_s) and duration_s > 0):
        raise ValueError("Route duration must be positive")

    lengths = segment_lengths_m(coords)
    durations: list[float] | None = None
    if segment_durations is not None and len(segment_durations) == len(lengths):
        candidate = [float(d) for d in segment_durations]
        if all(math.isfinite(d) and d >= 0 for d in candidate) and sum(candidate) > 0:
            durations = candidate
    if durations is None:
        total_length = sum(lengths)
        if total_length <= 0:
            raise ValueError("Route geometry has zero length")
        durations = [length / total_length * duration_s for length in lengths]

    # Normalise the profile so the final vertex lands exactly on the provider's
    # reported duration (the two differ only by provider-side rounding).
    scale = duration_s / sum(durations)
    elapsed = [0.0]
    for d in durations:
        elapsed.append(elapsed[-1] + d * scale)
    elapsed[-1] = duration_s

    return ProviderRoute(
        coordinates=tuple(coords),
        elapsed_seconds=tuple(elapsed),
        distance_m=float(distance_m),
        duration_s=float(duration_s),
        via=via,
    )


def _top_road_names(weighted_names: Counter, limit: int = 2) -> str | None:
    names = [name for name, _ in weighted_names.most_common(limit) if name]
    return " · ".join(names) if names else None


class ValhallaRouteProvider:
    """Valhalla ``truck`` costing (keyless public FOSSGIS instance by default).

    Valhalla returns the best route plus up to ``max_alternates`` alternatives
    (2 on the public instance), giving at most three routes.
    """

    name = "valhalla"
    display_name = "Valhalla"
    profile = "truck"
    attribution = "Routing © Valhalla (FOSSGIS e.V.), map data © OpenStreetMap contributors"

    def __init__(self, base_url: str | None = None) -> None:
        self.base_url = (base_url or settings.VALHALLA_BASE_URL).rstrip("/")
        self._client = shared_client("valhalla", read_timeout=30.0)

    def fetch_routes(self, origin: LatLon, destination: LatLon) -> list[ProviderRoute]:
        body = {
            "locations": [
                {"lat": origin[0], "lon": origin[1]},
                {"lat": destination[0], "lon": destination[1]},
            ],
            "costing": self.profile,
            "alternates": REQUESTED_ROUTE_COUNT - 1,
            "units": "kilometers",
            "directions_type": "maneuvers",
            "shape_format": "polyline6",
        }
        try:
            payload = request_json(
                self._client, "POST", f"{self.base_url}/route", provider="Valhalla routing", json=body
            )
        except ProviderRejectedRequest as exc:
            raise _interpret_valhalla_error(exc) from exc

        trips = [payload.get("trip")] + [alt.get("trip") for alt in payload.get("alternates") or []]
        routes: list[ProviderRoute] = []
        for trip in trips:
            try:
                routes.append(self._parse_trip(trip))
            except (KeyError, TypeError, ValueError, IndexError) as exc:
                logger.warning("Discarding malformed Valhalla trip: %s", exc)
        if not routes:
            raise ProviderError("Valhalla routing", "The routing provider returned no usable routes.")
        return routes

    @staticmethod
    def _parse_trip(trip: dict[str, Any]) -> ProviderRoute:
        coords: list[LatLon] = []
        durations: list[float] = []
        names: Counter = Counter()
        for leg in trip["legs"]:
            leg_coords = decode_polyline(leg["shape"], 6)
            leg_durations = [0.0] * max(len(leg_coords) - 1, 0)
            lengths = segment_lengths_m(leg_coords)
            for maneuver in leg["maneuvers"]:
                begin = int(maneuver["begin_shape_index"])
                end = int(maneuver["end_shape_index"])
                seconds = float(maneuver.get("time", 0.0))
                if not leg_durations or seconds <= 0:
                    continue
                if end > begin:
                    span = sum(lengths[begin:end])
                    if span > 0:
                        # Spread the maneuver's time over its segments by length.
                        for i in range(begin, end):
                            leg_durations[i] += seconds * lengths[i] / span
                    else:
                        leg_durations[begin] += seconds
                else:
                    leg_durations[min(max(begin - 1, 0), len(leg_durations) - 1)] += seconds
                for street in maneuver.get("street_names") or []:
                    names[street] += float(maneuver.get("length", 0.0))
            if coords and leg_coords and coords[-1] == leg_coords[0]:
                # Consecutive legs share their joining vertex.
                leg_coords = leg_coords[1:]
            elif coords:
                durations.append(0.0)
            coords.extend(leg_coords)
            durations.extend(leg_durations)

        summary = trip["summary"]
        return build_route(
            coords,
            durations,
            distance_m=float(summary["length"]) * 1000.0,
            duration_s=float(summary["time"]),
            via=_top_road_names(names),
        )


def _interpret_valhalla_error(exc: ProviderRejectedRequest) -> Exception:
    payload = exc.upstream_payload if isinstance(exc.upstream_payload, dict) else {}
    code = payload.get("error_code")
    # Documented Valhalla error codes: 171 no suitable edges near location,
    # 442/443 no path found / unconnected regions, 154 path exceeds max distance.
    if code in {170, 171, 172, 442, 443}:
        return NoRouteFound()
    if code in {150, 154, 155}:
        return RouteTooLong(
            "This trip exceeds the routing provider's maximum distance. Try closer locations."
        )
    return ProviderError("Valhalla routing", upstream_status=exc.upstream_status)


class OsrmRouteProvider:
    """OSRM ``driving`` profile (car speeds; the public demo server has no truck profile)."""

    name = "osrm"
    display_name = "OSRM"
    profile = "driving"
    attribution = "Routing © OSRM (FOSSGIS e.V.), map data © OpenStreetMap contributors"

    def __init__(self, base_url: str | None = None) -> None:
        self.base_url = (base_url or settings.OSRM_BASE_URL).rstrip("/")
        self._client = shared_client("osrm", read_timeout=30.0)

    def fetch_routes(self, origin: LatLon, destination: LatLon) -> list[ProviderRoute]:
        # OSRM uses lon,lat order in the URL path.
        path = f"{origin[1]:.6f},{origin[0]:.6f};{destination[1]:.6f},{destination[0]:.6f}"
        params = {
            "alternatives": REQUESTED_ROUTE_COUNT,
            "overview": "full",
            "geometries": "polyline6",
            "annotations": "duration",
            "steps": "false",
        }
        try:
            payload = request_json(
                self._client,
                "GET",
                f"{self.base_url}/route/v1/{self.profile}/{path}",
                provider="OSRM routing",
                params=params,
            )
        except ProviderRejectedRequest as exc:
            body = exc.upstream_payload if isinstance(exc.upstream_payload, dict) else {}
            if body.get("code") in {"NoRoute", "NoSegment"}:
                raise NoRouteFound() from exc
            raise ProviderError("OSRM routing", upstream_status=exc.upstream_status) from exc

        if payload.get("code") != "Ok":
            if payload.get("code") in {"NoRoute", "NoSegment"}:
                raise NoRouteFound()
            raise ProviderError("OSRM routing")

        routes: list[ProviderRoute] = []
        for raw in (payload.get("routes") or [])[:REQUESTED_ROUTE_COUNT]:
            try:
                coords = decode_polyline(raw["geometry"], 6)
                durations: list[float] = []
                for leg in raw["legs"]:
                    durations.extend(leg.get("annotation", {}).get("duration") or [])
                summaries = [leg.get("summary") for leg in raw["legs"] if leg.get("summary")]
                routes.append(
                    build_route(
                        coords,
                        durations,
                        distance_m=float(raw["distance"]),
                        duration_s=float(raw["duration"]),
                        via=" · ".join(summaries) or None,
                    )
                )
            except (KeyError, TypeError, ValueError) as exc:
                logger.warning("Discarding malformed OSRM route: %s", exc)
        if not routes:
            raise ProviderError("OSRM routing", "The routing provider returned no usable routes.")
        return routes


class CachedRouteProvider:
    """Short-lived cache so changing the sampling interval doesn't re-route."""

    def __init__(self, inner: RouteProvider) -> None:
        self.inner = inner
        self.name = inner.name
        self.display_name = inner.display_name
        self.profile = inner.profile
        self.attribution = inner.attribution

    def fetch_routes(self, origin: LatLon, destination: LatLon) -> list[ProviderRoute]:
        raw_key = (
            f"{self.name}:{self.profile}:{origin[0]:.5f},{origin[1]:.5f}:"
            f"{destination[0]:.5f},{destination[1]:.5f}"
        )
        key = "routes:v1:" + hashlib.sha256(raw_key.encode()).hexdigest()
        cached = cache.get(key)
        if cached is not None:
            return cached
        routes = self.inner.fetch_routes(origin, destination)
        cache.set(key, routes, settings.ROUTE_CACHE_TTL_SECONDS)
        return routes


def get_route_provider() -> RouteProvider:
    provider = settings.ROUTING_PROVIDER
    if provider == "valhalla":
        return CachedRouteProvider(ValhallaRouteProvider())
    if provider == "osrm":
        return CachedRouteProvider(OsrmRouteProvider())
    raise ProviderNotConfigured(f"Unsupported routing provider '{provider}'.")
