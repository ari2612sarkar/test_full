"""End-to-end route analysis workflow.

geocode -> fetch alternative routes -> sample checkpoints along road geometry
-> checkpoint ETAs -> batched weather at each ETA -> risk per checkpoint
-> distance-weighted route summaries -> safety-first ranking -> response.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

from django.utils import timezone

from routing.exceptions import InvalidAnalysisRequest, RouteTooLong
from routing.services.checkpoint_sampler import SampledCheckpoint, sample_checkpoints
from routing.services.geo import LatLon, haversine_m
from routing.services.geocoding import Geocoder, get_geocoder
from routing.services.heatmap import HEATMAP_HOURS, build_corridor_heatmap
from routing.services.presenters import RouteResult, build_warnings, present_analysis
from routing.services.risk_engine import assess_checkpoint
from routing.services.route_provider import (
    REQUESTED_ROUTE_COUNT,
    ProviderRoute,
    RouteProvider,
    get_route_provider,
)
from routing.services.route_ranker import RankingInput, rank_routes, summarize_route_risk
from routing.services.weather_provider import (
    PointForecast,
    WeatherProvider,
    get_weather_provider,
    lookup_weather,
)

# Bounds the weather queries per analysis (e.g. 2,800 mi at 10 mi ≈ 280 per route).
MAX_CHECKPOINTS_PER_ROUTE = 400
MIN_TRIP_METERS = 800.0
ROUTE_LABELS = ("A", "B", "C", "D", "E")


@dataclass(frozen=True)
class AnalysisRequest:
    origin: str
    destination: str
    departure: datetime  # timezone-aware
    timezone_name: str
    load_weight_lb: Decimal
    sampling_interval_miles: int


@dataclass(frozen=True)
class CheckpointResult:
    sample: SampledCheckpoint
    eta: datetime
    weather_point_index: int


class RouteAnalysisService:
    def __init__(
        self,
        geocoder: Geocoder | None = None,
        router: RouteProvider | None = None,
        weather: WeatherProvider | None = None,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self.geocoder = geocoder or get_geocoder()
        self.router = router or get_route_provider()
        self.weather = weather or get_weather_provider()
        self.clock = clock or timezone.now

    def analyze(self, request: AnalysisRequest) -> dict[str, Any]:
        tz = ZoneInfo(request.timezone_name)
        departure = request.departure.astimezone(UTC)

        origin = self.geocoder.geocode(request.origin, field="origin")
        destination = self.geocoder.geocode(request.destination, field="destination")
        if haversine_m((origin.lat, origin.lon), (destination.lat, destination.lon)) < MIN_TRIP_METERS:
            raise InvalidAnalysisRequest(
                "Origin and destination resolve to the same place. Choose two different locations.",
                details={"field": "destination"},
            )

        provider_routes = self.router.fetch_routes(
            (origin.lat, origin.lon), (destination.lat, destination.lon)
        )
        sampled_routes = [self._sample(route, request.sampling_interval_miles) for route in provider_routes]

        # One weather query per distinct location, shared by all routes and the heatmap.
        point_index: dict[LatLon, int] = {}
        routes_checkpoints: list[list[CheckpointResult]] = []
        for samples in sampled_routes:
            results = []
            for sample in samples:
                key = (round(sample.position[0], 3), round(sample.position[1], 3))
                index = point_index.setdefault(key, len(point_index))
                results.append(
                    CheckpointResult(sample, departure + timedelta(seconds=sample.elapsed_seconds), index)
                )
            routes_checkpoints.append(results)
        weather_points = list(point_index)

        latest_arrival = max(departure + timedelta(seconds=r.duration_s) for r in provider_routes)
        window_end = max(departure + timedelta(hours=HEATMAP_HOURS), latest_arrival)
        batch = self.weather.fetch_hourly(weather_points, departure, window_end)

        route_results = [
            self._evaluate_route(
                route_id=f"route-{ROUTE_LABELS[i].lower()}",
                label=f"Route {ROUTE_LABELS[i]}",
                provider_rank=i,
                route=route,
                checkpoints=checkpoints,
                forecasts=batch.forecasts,
                coverage_end=batch.coverage_end,
                load_lb=request.load_weight_lb,
            )
            for i, (route, checkpoints) in enumerate(zip(provider_routes, routes_checkpoints, strict=True))
        ]

        ranking = rank_routes(
            [RankingInput(r.route_id, r.label, r.summary, r.route.duration_s) for r in route_results]
        )
        heatmap = build_corridor_heatmap(
            weather_points, batch.forecasts, departure, batch.coverage_end, request.load_weight_lb, tz
        )
        warnings = build_warnings(
            route_results=route_results,
            ranking=ranking,
            requested_route_count=REQUESTED_ROUTE_COUNT,
            weather_failures=batch.failure_reasons,
            coverage_end=batch.coverage_end,
            heatmap_end=departure + timedelta(hours=HEATMAP_HOURS),
            tz=tz,
        )
        return present_analysis(
            analysis_id=str(uuid.uuid4()),
            generated_at=self.clock(),
            request=request,
            tz=tz,
            departure=departure,
            origin=origin,
            destination=destination,
            router=self.router,
            weather=self.weather,
            coverage_end=batch.coverage_end,
            route_results=route_results,
            ranking=ranking,
            heatmap=heatmap,
            warnings=warnings,
            requested_route_count=REQUESTED_ROUTE_COUNT,
        )

    @staticmethod
    def _sample(route: ProviderRoute, interval_miles: int) -> list[SampledCheckpoint]:
        samples = sample_checkpoints(route, interval_miles)
        if len(samples) > MAX_CHECKPOINTS_PER_ROUTE:
            raise RouteTooLong(
                f"This route would need {len(samples)} checkpoints at a {interval_miles}-mile interval "
                f"(limit {MAX_CHECKPOINTS_PER_ROUTE}). Choose a larger sampling interval.",
                details={"field": "sampling_interval_miles"},
            )
        return samples

    @staticmethod
    def _evaluate_route(
        *,
        route_id: str,
        label: str,
        provider_rank: int,
        route: ProviderRoute,
        checkpoints: list[CheckpointResult],
        forecasts: list[PointForecast],
        coverage_end: datetime,
        load_lb: Decimal,
    ) -> RouteResult:
        lookups = [
            lookup_weather(forecasts[cp.weather_point_index], cp.eta, coverage_end) for cp in checkpoints
        ]
        assessments = [
            assess_checkpoint(lookup.weather if lookup.unavailable_reason is None else None, load_lb)
            for lookup in lookups
        ]
        summary = summarize_route_risk(
            [cp.sample.distance_miles for cp in checkpoints], [a.level for a in assessments]
        )
        return RouteResult(
            route_id=route_id,
            label=label,
            provider_rank=provider_rank,
            route=route,
            checkpoints=[cp.sample for cp in checkpoints],
            etas=[cp.eta for cp in checkpoints],
            lookups=lookups,
            assessments=assessments,
            summary=summary,
        )


def run_analysis(request: AnalysisRequest) -> dict[str, Any]:
    return RouteAnalysisService().analyze(request)
