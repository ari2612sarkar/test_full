"""Hourly weather forecasts for route checkpoints.

Open-Meteo is queried with batched multi-location requests (comma-separated
coordinates), bounded concurrency, retry/backoff via ``request_json``, and a
short-lived cache of normalised series. Values are converted explicitly into
the risk engine's units (mph, in/h) and checked against the units the provider
declares in ``hourly_units``.

Forecast-time matching policy
-----------------------------
Open-Meteo's hourly ``rain``, ``showers`` and ``snowfall`` at timestamp H are
totals for the *preceding* hour (H-1h, H]. For an arrival time t we therefore
use the first forecast hour H >= t, whose accumulation window contains t, and
treat that hourly total as the intensity in in/h. Wind speed is the
instantaneous value at H (at most 59 minutes after arrival). The forecast hour
actually used is returned with every checkpoint.

Missing or out-of-horizon data is reported as unavailable and never filled in.
"""

from __future__ import annotations

import logging
import math
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any, Protocol

from django.conf import settings
from django.core.cache import cache
from django.utils import timezone

from routing.exceptions import (
    ProviderError,
    ProviderNotConfigured,
    ProviderRateLimited,
    ProviderTimeout,
)
from routing.services.geo import LatLon
from routing.services.http import RetryPolicy, request_json, shared_client
from routing.services.units import cm_to_inches, kmh_to_mph, mm_to_inches, to_decimal

logger = logging.getLogger(__name__)

HOUR = timedelta(hours=1)

# Reasons a checkpoint or heatmap cell has no usable forecast.
REASON_BEYOND_HORIZON = "beyond_forecast_horizon"
REASON_PROVIDER_ERROR = "provider_error"
REASON_RATE_LIMITED = "provider_rate_limited"
REASON_TIMEOUT = "provider_timeout"
REASON_INCOMPLETE = "incomplete_forecast"
REASON_MISSING_HOUR = "missing_forecast_hour"


@dataclass(frozen=True)
class HourlyWeather:
    time: datetime  # UTC timestamp of the forecast hour used
    wind_speed_mph: Decimal | None
    rain_in_per_hr: Decimal | None
    snow_in_per_hr: Decimal | None

    @property
    def is_complete(self) -> bool:
        return None not in (self.wind_speed_mph, self.rain_in_per_hr, self.snow_in_per_hr)


@dataclass(frozen=True)
class WeatherSeries:
    """Hourly records keyed by the UNIX timestamp of each forecast hour."""

    records: dict[int, HourlyWeather]


@dataclass(frozen=True)
class PointForecast:
    series: WeatherSeries | None
    unavailable_reason: str | None = None


@dataclass(frozen=True)
class WeatherBatch:
    forecasts: list[PointForecast]  # aligned with the requested points
    coverage_end: datetime  # last forecast hour the provider can serve (UTC)
    failure_reasons: frozenset[str]


@dataclass(frozen=True)
class WeatherLookup:
    weather: HourlyWeather | None
    requested_time: datetime
    forecast_time: datetime
    unavailable_reason: str | None


class WeatherProvider(Protocol):
    name: str
    display_name: str
    attribution: str

    def fetch_hourly(self, points: Sequence[LatLon], start: datetime, end: datetime) -> WeatherBatch: ...


def forecast_hour_for(moment: datetime) -> datetime:
    """First whole UTC hour at or after ``moment`` (see module docstring)."""

    moment = moment.astimezone(UTC)
    floored = moment.replace(minute=0, second=0, microsecond=0)
    return floored if floored == moment else floored + HOUR


def lookup_weather(forecast: PointForecast, moment: datetime, coverage_end: datetime) -> WeatherLookup:
    """Resolve the forecast record for an arrival time, or explain why there is none."""

    hour = forecast_hour_for(moment)
    if forecast.series is None:
        return WeatherLookup(None, moment, hour, forecast.unavailable_reason or REASON_PROVIDER_ERROR)
    if hour > coverage_end:
        return WeatherLookup(None, moment, hour, REASON_BEYOND_HORIZON)
    record = forecast.series.records.get(int(hour.timestamp()))
    if record is None:
        return WeatherLookup(None, moment, hour, REASON_MISSING_HOUR)
    if not record.is_complete:
        return WeatherLookup(record, moment, hour, REASON_INCOMPLETE)
    return WeatherLookup(record, moment, hour, None)


class OpenMeteoProvider:
    name = "open_meteo"
    display_name = "Open-Meteo"
    attribution = "Weather data by Open-Meteo.com (CC BY 4.0)"

    HOURLY_VARIABLES = ("wind_speed_10m", "rain", "showers", "snowfall")
    EXPECTED_UNITS = {"wind_speed_10m": "km/h", "rain": "mm", "showers": "mm", "snowfall": "cm"}
    # Open-Meteo serves today plus 15 more days; requests beyond that are rejected.
    FORECAST_DAYS_AHEAD = 15
    MAX_LOCATIONS_PER_REQUEST = 50
    MAX_CONCURRENT_REQUESTS = 4
    # ~1.1 km: finer than the forecast models' grids, and lets nearby checkpoints share a query.
    COORDINATE_DECIMALS = 2
    RETRY_POLICY = RetryPolicy(attempts=3, backoff_seconds=0.5, max_retry_after_seconds=3.0)

    def __init__(self, base_url: str | None = None, api_key: str | None = None) -> None:
        self.base_url = (base_url or settings.OPEN_METEO_BASE_URL).rstrip("/")
        self.api_key = api_key if api_key is not None else settings.OPEN_METEO_API_KEY
        self._client = shared_client("open_meteo", read_timeout=12.0)

    # -- public API ---------------------------------------------------------
    def coverage_end(self, now: datetime) -> datetime:
        last_day = now.astimezone(UTC).date() + timedelta(days=self.FORECAST_DAYS_AHEAD)
        return datetime(last_day.year, last_day.month, last_day.day, 23, tzinfo=UTC)

    def fetch_hourly(
        self,
        points: Sequence[LatLon],
        start: datetime,
        end: datetime,
        *,
        now: datetime | None = None,
    ) -> WeatherBatch:
        now = now or timezone.now()
        coverage_end = self.coverage_end(now)
        window_start = forecast_hour_for(start)
        window_end = min(forecast_hour_for(end), coverage_end)

        if window_start > window_end:
            unavailable = PointForecast(None, REASON_BEYOND_HORIZON)
            return WeatherBatch([unavailable] * len(points), coverage_end, frozenset())

        keys = [self._round(point) for point in points]
        unique = list(dict.fromkeys(keys))
        cache_keys = {k: self._cache_key(k, window_start, window_end) for k in unique}
        cached = cache.get_many(list(cache_keys.values()))

        series_by_key: dict[LatLon, WeatherSeries] = {}
        missing: list[LatLon] = []
        for key in unique:
            hit = cached.get(cache_keys[key])
            if hit is not None:
                series_by_key[key] = hit
            else:
                missing.append(key)

        failures: dict[LatLon, str] = {}
        if missing:
            chunks = [
                missing[i : i + self.MAX_LOCATIONS_PER_REQUEST]
                for i in range(0, len(missing), self.MAX_LOCATIONS_PER_REQUEST)
            ]
            workers = min(self.MAX_CONCURRENT_REQUESTS, len(chunks))
            with ThreadPoolExecutor(max_workers=workers) as pool:
                results = list(
                    pool.map(lambda chunk: self._fetch_chunk(chunk, window_start, window_end), chunks)
                )
            fresh: dict[str, WeatherSeries] = {}
            for chunk, (series_list, reason) in zip(chunks, results, strict=True):
                for key, series in zip(chunk, series_list or [None] * len(chunk), strict=True):
                    if series is None:
                        failures[key] = reason or REASON_PROVIDER_ERROR
                    else:
                        series_by_key[key] = series
                        fresh[cache_keys[key]] = series
            if fresh:
                cache.set_many(fresh, settings.WEATHER_CACHE_TTL_SECONDS)

        forecasts = [
            PointForecast(series_by_key[key])
            if key in series_by_key
            else PointForecast(None, failures.get(key, REASON_PROVIDER_ERROR))
            for key in keys
        ]
        return WeatherBatch(forecasts, coverage_end, frozenset(failures.values()))

    # -- internals ----------------------------------------------------------
    def _round(self, point: LatLon) -> LatLon:
        return (round(point[0], self.COORDINATE_DECIMALS), round(point[1], self.COORDINATE_DECIMALS))

    def _cache_key(self, point: LatLon, start: datetime, end: datetime) -> str:
        return (
            f"weather:v1:{self.name}:{point[0]:.2f},{point[1]:.2f}:"
            f"{int(start.timestamp())}-{int(end.timestamp())}"
        )

    def _fetch_chunk(
        self, chunk: list[LatLon], start: datetime, end: datetime
    ) -> tuple[list[WeatherSeries | None] | None, str | None]:
        params: dict[str, Any] = {
            "latitude": ",".join(f"{lat:.2f}" for lat, _ in chunk),
            "longitude": ",".join(f"{lon:.2f}" for _, lon in chunk),
            "hourly": ",".join(self.HOURLY_VARIABLES),
            "start_hour": start.strftime("%Y-%m-%dT%H:%M"),
            "end_hour": end.strftime("%Y-%m-%dT%H:%M"),
            "timezone": "GMT",
            "timeformat": "unixtime",
            "wind_speed_unit": "kmh",
            "precipitation_unit": "mm",
        }
        if self.api_key:
            params["apikey"] = self.api_key
        try:
            payload = request_json(
                self._client,
                "GET",
                f"{self.base_url}/v1/forecast",
                provider="Open-Meteo weather",
                params=params,
                policy=self.RETRY_POLICY,
            )
            locations = payload if isinstance(payload, list) else [payload]
            if len(locations) != len(chunk):
                raise ProviderError("Open-Meteo weather", "Unexpected number of locations returned.")
            return [self._parse_location(location) for location in locations], None
        except ProviderRateLimited:
            logger.warning("Open-Meteo rate limited a batch of %d locations", len(chunk))
            return None, REASON_RATE_LIMITED
        except ProviderTimeout:
            logger.warning("Open-Meteo timed out for a batch of %d locations", len(chunk))
            return None, REASON_TIMEOUT
        except (ProviderError, KeyError, TypeError, ValueError) as exc:
            logger.warning("Open-Meteo batch failed: %s", type(exc).__name__)
            return None, REASON_PROVIDER_ERROR

    def _parse_location(self, location: dict[str, Any]) -> WeatherSeries:
        units = location["hourly_units"]
        for variable, expected in self.EXPECTED_UNITS.items():
            if units.get(variable) != expected:
                # Refuse to guess conversions for units we didn't ask for.
                raise ValueError(f"Unexpected unit for {variable}: {units.get(variable)!r}")

        hourly = location["hourly"]
        times = hourly["time"]
        columns = {name: hourly[name] for name in self.HOURLY_VARIABLES}
        if any(len(values) != len(times) for values in columns.values()):
            raise ValueError("Hourly arrays have inconsistent lengths")

        records: dict[int, HourlyWeather] = {}
        for i, timestamp in enumerate(times):
            wind = _measurement(columns["wind_speed_10m"][i])
            rain = _measurement(columns["rain"][i])
            showers = _measurement(columns["showers"][i])
            snow = _measurement(columns["snowfall"][i])
            records[int(timestamp)] = HourlyWeather(
                time=datetime.fromtimestamp(int(timestamp), tz=UTC),
                wind_speed_mph=kmh_to_mph(wind) if wind is not None else None,
                # Liquid precipitation = stratiform rain + convective showers.
                rain_in_per_hr=(
                    mm_to_inches(rain + showers) if rain is not None and showers is not None else None
                ),
                snow_in_per_hr=cm_to_inches(snow) if snow is not None else None,
            )
        return WeatherSeries(records)


def _measurement(value: Any) -> Decimal | None:
    """Validate one provider value; null, negative, or non-finite values are missing."""

    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)) and math.isfinite(value) and value >= 0:
        return to_decimal(value)
    return None


def get_weather_provider() -> WeatherProvider:
    provider = settings.WEATHER_PROVIDER
    if provider == "open_meteo":
        return OpenMeteoProvider()
    raise ProviderNotConfigured(f"Unsupported weather provider '{provider}'.")
