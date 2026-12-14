"""Shape analysis results into the public JSON contract.

Units are explicit in field names (``_miles``, ``_mph``, ``_in_per_hr``,
``_seconds``). Times are ISO 8601 with offsets in the trip's timezone.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Any
from zoneinfo import ZoneInfo

from routing.services.checkpoint_sampler import SampledCheckpoint
from routing.services.geo import METERS_PER_MILE, simplify
from routing.services.geocoding import GeocodedPlace
from routing.services.risk_engine import RiskAssessment, RiskLevel, risk_rules_metadata
from routing.services.route_provider import ProviderRoute
from routing.services.route_ranker import CRITERIA, RankingResult, RouteRiskSummary, coverage_miles
from routing.services.weather_provider import (
    REASON_BEYOND_HORIZON,
    REASON_INCOMPLETE,
    REASON_MISSING_HOUR,
    REASON_PROVIDER_ERROR,
    REASON_RATE_LIMITED,
    REASON_TIMEOUT,
    WeatherLookup,
)

if TYPE_CHECKING:
    from routing.services.analysis_service import AnalysisRequest

# Display-only simplification (~11 m); sampling always uses full geometry.
DISPLAY_TOLERANCE_DEG = 0.0001

UNAVAILABLE_MESSAGES = {
    REASON_BEYOND_HORIZON: "Arrival is beyond the weather provider's forecast horizon.",
    REASON_RATE_LIMITED: "The weather provider rate-limited this request.",
    REASON_TIMEOUT: "The weather provider did not respond in time.",
    REASON_PROVIDER_ERROR: "The weather provider returned an error.",
    REASON_INCOMPLETE: "The forecast is missing one or more required variables.",
    REASON_MISSING_HOUR: "No forecast exists for this hour.",
}

UNITS = {
    "distance": "mi",
    "duration": "s",
    "wind_speed": "mph",
    "rain_intensity": "in/h",
    "snow_intensity": "in/h",
    "load_weight": "lb",
}


@dataclass(frozen=True)
class RouteResult:
    route_id: str
    label: str
    provider_rank: int
    route: ProviderRoute
    checkpoints: list[SampledCheckpoint]
    etas: list[datetime]
    lookups: list[WeatherLookup]
    assessments: list[RiskAssessment]
    summary: RouteRiskSummary


def _iso(moment: datetime, tz: ZoneInfo) -> str:
    """ISO 8601 in the trip timezone, rounded to the second for readability."""

    rounded = (moment + timedelta(microseconds=500_000)).replace(microsecond=0)
    return rounded.astimezone(tz).isoformat()


def _level(level: RiskLevel | None) -> str:
    return level.name if level is not None else "UNKNOWN"


def _num(value: Any, digits: int) -> float | None:
    return None if value is None else round(float(value), digits)


def _place(place: GeocodedPlace) -> dict[str, Any]:
    return {"query": place.query, "label": place.label, "lat": place.lat, "lon": place.lon}


def _present_checkpoint(
    route_id: str,
    sample: SampledCheckpoint,
    eta: datetime,
    covered: float,
    lookup: WeatherLookup,
    assessment: RiskAssessment,
    tz: ZoneInfo,
) -> dict[str, Any]:
    weather = lookup.weather
    available = lookup.unavailable_reason is None
    return {
        "id": f"{route_id}-cp-{sample.index}",
        "index": sample.index,
        "kind": sample.kind,
        "lat": round(sample.position[0], 5),
        "lon": round(sample.position[1], 5),
        "distance_miles": round(sample.distance_miles, 2),
        "covered_miles": round(covered, 2),
        "elapsed_seconds": round(sample.elapsed_seconds),
        "eta": _iso(eta, tz),
        "weather": {
            "status": "available" if available else "unavailable",
            "unavailable_reason": lookup.unavailable_reason,
            "unavailable_message": UNAVAILABLE_MESSAGES.get(lookup.unavailable_reason or ""),
            "requested_time": _iso(lookup.requested_time, tz),
            "forecast_time": _iso(lookup.forecast_time, tz),
            "wind_speed_mph": _num(weather.wind_speed_mph, 2) if weather else None,
            "rain_in_per_hr": _num(weather.rain_in_per_hr, 3) if weather else None,
            "snow_in_per_hr": _num(weather.snow_in_per_hr, 3) if weather else None,
        },
        "risk": {
            "level": _level(assessment.level),
            "weather_level": _level(assessment.weather_level),
            "wind_level": _level(assessment.wind_level),
            "load_adjusted_wind_level": _level(assessment.load_adjusted_wind_level),
            "rain_level": _level(assessment.rain_level),
            "snow_level": _level(assessment.snow_level),
            "load_rule": (
                {"id": assessment.load_rule.id, "description": assessment.load_rule.description}
                if assessment.load_rule
                else None
            ),
            "drivers": list(assessment.drivers),
        },
    }


def _present_summary(summary: RouteRiskSummary) -> dict[str, Any]:
    return {
        "overall_level": _level(summary.worst_level),
        "miles_by_level": {
            **{level.name: round(summary.miles(level), 2) for level in RiskLevel},
            "UNKNOWN": round(summary.unknown_miles, 2),
        },
        "average_risk_score": _num(summary.average_risk, 3),
        "weather_coverage_ratio": round(summary.coverage_ratio, 4),
    }


def _present_route(result: RouteResult, tz: ZoneInfo, departure: datetime) -> dict[str, Any]:
    route = result.route
    covered = coverage_miles([c.distance_miles for c in result.checkpoints])
    geometry = simplify(route.coordinates, DISPLAY_TOLERANCE_DEG)
    return {
        "id": result.route_id,
        "label": result.label,
        "provider_rank": result.provider_rank,
        "via": route.via,
        "distance_miles": round(route.distance_m / METERS_PER_MILE, 2),
        "duration_seconds": round(route.duration_s),
        "departure_time": _iso(departure, tz),
        "arrival_time": _iso(result.etas[-1], tz),
        "geometry": [[round(lat, 5), round(lon, 5)] for lat, lon in geometry],
        "risk_summary": _present_summary(result.summary),
        "checkpoints": [
            _present_checkpoint(result.route_id, sample, eta, cov, lookup, assessment, tz)
            for sample, eta, cov, lookup, assessment in zip(
                result.checkpoints, result.etas, covered, result.lookups, result.assessments, strict=True
            )
        ],
    }


def _present_ranking(ranking: RankingResult) -> dict[str, Any]:
    return {
        "status": ranking.status,
        "recommended_route_id": ranking.recommended_route_id,
        "reasons": ranking.reasons,
        "criteria": [
            {"key": c.key, "label": c.label[0].upper() + c.label[1:], "better": c.comparative}
            for c in CRITERIA
        ],
        "ranking": [
            {
                "route_id": r.route_id,
                "rank": r.rank,
                "values": r.values,
                "deciding_criterion": r.deciding_criterion,
                "explanation": r.explanation,
            }
            for r in ranking.ranked
        ],
    }


def _warning(code: str, message: str, route_id: str | None = None) -> dict[str, Any]:
    return {"code": code, "message": message, "route_id": route_id}


def build_warnings(
    *,
    route_results: list[RouteResult],
    ranking: RankingResult,
    requested_route_count: int,
    weather_failures: Iterable[str],
    coverage_end: datetime,
    heatmap_end: datetime,
    tz: ZoneInfo,
) -> list[dict[str, Any]]:
    warnings: list[dict[str, Any]] = []
    count = len(route_results)
    if count < requested_route_count:
        warnings.append(
            _warning(
                "fewer_routes_than_requested",
                f"The routing provider returned {count} distinct route{'s' if count != 1 else ''} "
                f"for this trip (requested {requested_route_count}). Only genuine provider "
                "alternatives are shown.",
            )
        )

    failures = set(weather_failures)
    all_unknown = all(r.summary.known_miles <= 0 for r in route_results)
    if failures:
        reason = UNAVAILABLE_MESSAGES.get(sorted(failures)[0], "The weather provider failed.")
        if all_unknown:
            warnings.append(
                _warning(
                    "weather_unavailable",
                    f"Weather data could not be retrieved. {reason} Risk cannot be assessed; please retry.",
                )
            )
        else:
            warnings.append(
                _warning(
                    "weather_partial",
                    f"Some weather data could not be retrieved. {reason} "
                    "Affected checkpoints are shown as Unknown.",
                )
            )

    horizon_text = coverage_end.astimezone(tz).strftime("%b %d, %Y %H:%M %Z")
    beyond = any(
        lookup.unavailable_reason == REASON_BEYOND_HORIZON for r in route_results for lookup in r.lookups
    )
    if beyond:
        warnings.append(
            _warning(
                "beyond_forecast_horizon",
                f"Forecasts are only available until {horizon_text}. Checkpoints reached after "
                "that are shown as Unknown, not Low.",
            )
        )
    elif heatmap_end > coverage_end:
        warnings.append(
            _warning(
                "heatmap_beyond_forecast_horizon",
                f"Forecast slider hours after {horizon_text} are beyond the forecast horizon.",
            )
        )

    for result in route_results:
        unknown = result.summary.unknown_miles
        if result.summary.known_miles > 0 and unknown > 0.05:
            share = unknown / result.summary.total_miles * 100
            warnings.append(
                _warning(
                    "route_partial_coverage",
                    f"{result.label}: {unknown:.1f} mi ({share:.0f}%) have no forecast; its ranking "
                    "uses the miles with forecast data only.",
                    result.route_id,
                )
            )

    if ranking.status == "insufficient_data":
        warnings.append(
            _warning(
                "recommendation_unavailable",
                "No route has forecast data, so no recommendation can be made.",
            )
        )
    elif ranking.recommended_route_id is not None:
        winner = next(r for r in route_results if r.route_id == ranking.recommended_route_id)
        if winner.summary.miles(RiskLevel.NO_TRAVEL) > 0:
            warnings.append(
                _warning(
                    "no_travel_on_all_routes",
                    "Every route crosses No Travel conditions at the forecast arrival times. "
                    "Consider delaying departure.",
                    winner.route_id,
                )
            )
    return warnings


def present_analysis(
    *,
    analysis_id: str,
    generated_at: datetime,
    request: AnalysisRequest,
    tz: ZoneInfo,
    departure: datetime,
    origin: GeocodedPlace,
    destination: GeocodedPlace,
    router: Any,
    weather: Any,
    coverage_end: datetime,
    route_results: list[RouteResult],
    ranking: RankingResult,
    heatmap: dict[str, Any],
    warnings: list[dict[str, Any]],
    requested_route_count: int,
) -> dict[str, Any]:
    return {
        "analysis": {
            "id": analysis_id,
            "generated_at": _iso(generated_at, tz),
            "origin": _place(origin),
            "destination": _place(destination),
            "departure": {
                "local": _iso(departure, tz),
                "utc": departure.isoformat().replace("+00:00", "Z"),
                "timezone": request.timezone_name,
            },
            "load_weight_lb": float(request.load_weight_lb),
            "sampling_interval_miles": request.sampling_interval_miles,
            "requested_route_count": requested_route_count,
            "returned_route_count": len(route_results),
            "units": UNITS,
            "providers": {
                "routing": {
                    "name": router.display_name,
                    "profile": router.profile,
                    "attribution": router.attribution,
                },
                "weather": {
                    "name": weather.display_name,
                    "attribution": weather.attribution,
                    "forecast_available_until": coverage_end.astimezone(tz).isoformat(),
                    "time_matching": (
                        "Each checkpoint uses the first forecast hour at or after its ETA; hourly "
                        "rain, showers and snowfall are totals for the preceding hour."
                    ),
                },
            },
        },
        "recommended_route_id": ranking.recommended_route_id,
        "recommendation": _present_ranking(ranking),
        "routes": [_present_route(r, tz, departure) for r in route_results],
        "heatmap": heatmap,
        "risk_rules": risk_rules_metadata(),
        "warnings": warnings,
    }
