"""Checkpoint sampling along a route's road geometry.

Checkpoints are placed every ``interval_miles`` of *road* distance measured
along the provider polyline (not straight-line distance between origin and
destination, and not every N-th vertex). The origin and destination are always
included, so the final interval may be shorter than the others.

Distance is measured with the Haversine formula per segment and then scaled so
the polyline's total matches the provider-reported route length (they differ by
~0.1-0.3% because providers measure on their own internal geometry). This keeps
checkpoint mileage, risk miles, and the displayed route distance consistent.

Elapsed time at a checkpoint is interpolated within the segment that contains
it, using the provider-derived elapsed-time profile of ``ProviderRoute``.
"""

from __future__ import annotations

import bisect
from dataclasses import dataclass
from typing import Literal

from routing.services.geo import METERS_PER_MILE, LatLon, cumulative_distances_m, interpolate
from routing.services.route_provider import ProviderRoute

ALLOWED_INTERVALS_MILES = (10, 25, 50)

# Avoid a sliver checkpoint a few metres before the destination.
_MIN_FINAL_GAP_MILES = 0.05

CheckpointKind = Literal["origin", "checkpoint", "destination"]


@dataclass(frozen=True)
class SampledCheckpoint:
    index: int
    kind: CheckpointKind
    position: LatLon
    distance_miles: float
    elapsed_seconds: float


def sample_checkpoints(route: ProviderRoute, interval_miles: float) -> list[SampledCheckpoint]:
    if interval_miles <= 0:
        raise ValueError("interval_miles must be positive")

    coords = route.coordinates
    raw_cumulative = cumulative_distances_m(coords)
    geometric_total = raw_cumulative[-1]
    if geometric_total <= 0:
        raise ValueError("Route geometry has zero length")

    total_miles = route.distance_m / METERS_PER_MILE
    scale = total_miles / geometric_total
    cumulative_miles = [d * scale for d in raw_cumulative]

    targets = [0.0]
    step = 1
    while step * interval_miles < total_miles - _MIN_FINAL_GAP_MILES:
        targets.append(step * interval_miles)
        step += 1
    targets.append(total_miles)

    checkpoints: list[SampledCheckpoint] = []
    last = len(targets) - 1
    for i, target in enumerate(targets):
        position, elapsed = _locate(target, cumulative_miles, coords, route.elapsed_seconds)
        kind: CheckpointKind = "origin" if i == 0 else "destination" if i == last else "checkpoint"
        if kind == "origin":
            position, elapsed = coords[0], 0.0
        elif kind == "destination":
            position, elapsed = coords[-1], route.duration_s
        checkpoints.append(
            SampledCheckpoint(
                index=i,
                kind=kind,
                position=position,
                distance_miles=target,
                elapsed_seconds=elapsed,
            )
        )
    return checkpoints


def _locate(
    target_miles: float,
    cumulative_miles: list[float],
    coords: tuple[LatLon, ...],
    elapsed: tuple[float, ...],
) -> tuple[LatLon, float]:
    """Interpolate position and elapsed time at ``target_miles`` along the route."""

    # Index of the first vertex strictly beyond the target; the target lies in
    # segment (i-1, i). bisect_right skips zero-length (duplicate) segments.
    i = bisect.bisect_right(cumulative_miles, target_miles)
    if i <= 0:
        return coords[0], elapsed[0]
    if i >= len(cumulative_miles):
        return coords[-1], elapsed[-1]
    start, end = cumulative_miles[i - 1], cumulative_miles[i]
    fraction = 0.0 if end == start else (target_miles - start) / (end - start)
    position = interpolate(coords[i - 1], coords[i], fraction)
    seconds = elapsed[i - 1] + (elapsed[i] - elapsed[i - 1]) * fraction
    return position, seconds
