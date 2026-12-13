"""Builders for synthetic provider data used across tests."""

from __future__ import annotations

import math
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from routing.services.geo import EARTH_RADIUS_M, LatLon, cumulative_distances_m
from routing.services.route_provider import ProviderRoute, build_route
from routing.services.weather_provider import HourlyWeather

# Length of one degree of longitude on the equator for the Haversine radius used.
EQUATOR_DEGREE_M = EARTH_RADIUS_M * math.pi / 180


def equator_route(
    degrees: float,
    points: int = 11,
    duration_s: float = 3600.0,
    segment_durations: Sequence[float] | None = None,
) -> ProviderRoute:
    """Straight route east along the equator with evenly spaced vertices."""

    coords = [(0.0, degrees * i / (points - 1)) for i in range(points)]
    total = cumulative_distances_m(coords)[-1]
    return build_route(coords, segment_durations, distance_m=total, duration_s=duration_s)


def route_from(coords: Sequence[LatLon], duration_s: float = 3600.0) -> ProviderRoute:
    total = cumulative_distances_m(coords)[-1]
    return build_route(coords, None, distance_m=total, duration_s=duration_s)


def weather(wind: str = "0", rain: str = "0", snow: str = "0") -> HourlyWeather:
    return HourlyWeather(
        time=datetime(2026, 12, 15, 12, tzinfo=UTC),
        wind_speed_mph=Decimal(wind),
        rain_in_per_hr=Decimal(rain),
        snow_in_per_hr=Decimal(snow),
    )


def hours(start: datetime, count: int) -> list[datetime]:
    return [start + timedelta(hours=i) for i in range(count)]


def encode_polyline(coords: Sequence[LatLon], precision: int = 6) -> str:
    """Test helper: encode coordinates in Google's polyline format."""

    factor = 10**precision
    output: list[str] = []
    prev_lat = prev_lon = 0
    for lat, lon in coords:
        ilat, ilon = round(lat * factor), round(lon * factor)
        for delta in (ilat - prev_lat, ilon - prev_lon):
            value = ~(delta << 1) if delta < 0 else delta << 1
            while value >= 0x20:
                output.append(chr((0x20 | (value & 0x1F)) + 63))
                value >>= 5
            output.append(chr(value + 63))
        prev_lat, prev_lon = ilat, ilon
    return "".join(output)


def valhalla_trip(coords: Sequence[LatLon], maneuver_splits: Sequence[tuple[int, int, float, str]]) -> dict:
    """Build a Valhalla trip. Each split is (begin_index, end_index, seconds, street)."""

    total_km = cumulative_distances_m(coords)[-1] / 1000
    maneuvers = [
        {
            "begin_shape_index": b,
            "end_shape_index": e,
            "time": t,
            "length": cumulative_distances_m(coords[b : e + 1])[-1] / 1000 if e > b else 0,
            "street_names": [street] if street else [],
        }
        for b, e, t, street in maneuver_splits
    ]
    return {
        "legs": [{"shape": encode_polyline(coords, 6), "maneuvers": maneuvers}],
        "summary": {"length": round(total_km, 3), "time": sum(m["time"] for m in maneuvers)},
    }
