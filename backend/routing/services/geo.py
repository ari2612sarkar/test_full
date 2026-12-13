"""Geospatial primitives shared by the routing services.

Coordinates are ``(latitude, longitude)`` tuples in decimal degrees throughout
the backend. Provider adapters are responsible for converting from their native
order (GeoJSON and OSRM use ``[lon, lat]``) before data reaches these helpers.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

LatLon = tuple[float, float]

EARTH_RADIUS_M = 6_371_008.8  # IUGG mean Earth radius
METERS_PER_MILE = 1609.344


def is_valid_coordinate(lat: float, lon: float) -> bool:
    return math.isfinite(lat) and math.isfinite(lon) and -90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0


def haversine_m(a: LatLon, b: LatLon) -> float:
    """Great-circle distance in metres between two points."""

    lat1, lon1 = math.radians(a[0]), math.radians(a[1])
    lat2, lon2 = math.radians(b[0]), math.radians(b[1])
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(min(1.0, math.sqrt(h)))


def segment_lengths_m(coords: Sequence[LatLon]) -> list[float]:
    return [haversine_m(coords[i], coords[i + 1]) for i in range(len(coords) - 1)]


def cumulative_distances_m(coords: Sequence[LatLon]) -> list[float]:
    """Cumulative along-path distance at each vertex; the first entry is 0."""

    totals = [0.0]
    for length in segment_lengths_m(coords):
        totals.append(totals[-1] + length)
    return totals


def interpolate(a: LatLon, b: LatLon, fraction: float) -> LatLon:
    """Linear interpolation between two nearby vertices.

    Route vertices are at most a few hundred metres apart, so linear
    interpolation in degrees is accurate to well under a metre. Longitudes are
    unwrapped first so a segment crossing the antimeridian (179.9 -> -179.9)
    interpolates across the short way instead of around the globe.
    """

    fraction = min(max(fraction, 0.0), 1.0)
    lat = a[0] + (b[0] - a[0]) * fraction
    lon_b = b[1]
    if lon_b - a[1] > 180.0:
        lon_b -= 360.0
    elif lon_b - a[1] < -180.0:
        lon_b += 360.0
    lon = a[1] + (lon_b - a[1]) * fraction
    if lon > 180.0:
        lon -= 360.0
    elif lon < -180.0:
        lon += 360.0
    return (lat, lon)


def decode_polyline(encoded: str, precision: int) -> list[LatLon]:
    """Decode a Google-style encoded polyline (lat/lon order) at ``precision`` digits."""

    factor = 10**precision
    coords: list[LatLon] = []
    index = lat = lon = 0
    length = len(encoded)
    while index < length:
        deltas = []
        for _ in range(2):
            shift = result = 0
            while True:
                if index >= length:
                    raise ValueError("Truncated polyline")
                byte = ord(encoded[index]) - 63
                index += 1
                result |= (byte & 0x1F) << shift
                shift += 5
                if byte < 0x20:
                    break
            deltas.append(~(result >> 1) if result & 1 else result >> 1)
        lat += deltas[0]
        lon += deltas[1]
        coords.append((lat / factor, lon / factor))
    return coords


def simplify(coords: Sequence[LatLon], tolerance_deg: float) -> list[LatLon]:
    """Ramer–Douglas–Peucker simplification for map display only.

    Never used for sampling or distance calculations, which always run on the
    full-resolution provider geometry. Implemented iteratively to avoid
    recursion limits on geometries with tens of thousands of vertices.
    """

    n = len(coords)
    if n <= 2:
        return list(coords)
    keep = [False] * n
    keep[0] = keep[-1] = True
    stack = [(0, n - 1)]
    tol_sq = tolerance_deg * tolerance_deg
    while stack:
        start, end = stack.pop()
        ax, ay = coords[start][1], coords[start][0]
        bx, by = coords[end][1], coords[end][0]
        dx, dy = bx - ax, by - ay
        seg_sq = dx * dx + dy * dy
        max_dist = -1.0
        max_index = start
        for i in range(start + 1, end):
            px, py = coords[i][1], coords[i][0]
            if seg_sq == 0:
                dist = (px - ax) ** 2 + (py - ay) ** 2
            else:
                t = ((px - ax) * dx + (py - ay) * dy) / seg_sq
                t = min(max(t, 0.0), 1.0)
                cx, cy = ax + t * dx, ay + t * dy
                dist = (px - cx) ** 2 + (py - cy) ** 2
            if dist > max_dist:
                max_dist = dist
                max_index = i
        if max_dist > tol_sq:
            keep[max_index] = True
            stack.append((start, max_index))
            stack.append((max_index, end))
    return [coords[i] for i in range(n) if keep[i]]
