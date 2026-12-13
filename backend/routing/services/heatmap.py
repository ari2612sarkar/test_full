"""Corridor weather heatmap frames for the 0–48 hour forecast slider.

Slider semantics: hour ``h`` is the absolute time ``departure + h hours`` and
every corridor point shows the forecast valid at that same instant (unlike
checkpoint risk, which uses each checkpoint's own ETA). Frames are built from
the hourly series already fetched for the route analysis, so moving the slider
never triggers another provider request. Risk values use the same risk engine
(including load rules) as the checkpoints; the frontend only maps them to colours.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

from routing.services.geo import LatLon
from routing.services.risk_engine import assess_checkpoint
from routing.services.weather_provider import PointForecast, lookup_weather

HEATMAP_HOURS = 48


def build_corridor_heatmap(
    points: Sequence[LatLon],
    forecasts: Sequence[PointForecast],
    departure: datetime,
    coverage_end: datetime,
    load_lb: Decimal,
    tz: ZoneInfo,
) -> dict[str, Any]:
    offsets = list(range(HEATMAP_HOURS + 1))
    moments = [departure + timedelta(hours=h) for h in offsets]

    risk: list[list[int | None]] = []
    wind: list[list[float | None]] = []
    rain: list[list[float | None]] = []
    snow: list[list[float | None]] = []
    forecast_times: list[str] = []
    available_hours = [False] * len(offsets)

    for forecast in forecasts:
        risk_row: list[int | None] = []
        wind_row: list[float | None] = []
        rain_row: list[float | None] = []
        snow_row: list[float | None] = []
        for h, moment in enumerate(moments):
            looked_up = lookup_weather(forecast, moment, coverage_end)
            weather = looked_up.weather
            if looked_up.unavailable_reason is None and weather is not None:
                assessment = assess_checkpoint(weather, load_lb)
                risk_row.append(int(assessment.level) if assessment.level is not None else None)
                wind_row.append(round(float(weather.wind_speed_mph or 0), 1))
                rain_row.append(round(float(weather.rain_in_per_hr or 0), 3))
                snow_row.append(round(float(weather.snow_in_per_hr or 0), 3))
                available_hours[h] = True
            else:
                risk_row.append(None)
                wind_row.append(None)
                rain_row.append(None)
                snow_row.append(None)
        risk.append(risk_row)
        wind.append(wind_row)
        rain.append(rain_row)
        snow.append(snow_row)

    if forecasts:
        forecast_times = [
            lookup_weather(forecasts[0], moment, coverage_end).forecast_time.astimezone(tz).isoformat()
            for moment in moments
        ]

    return {
        "hour_offsets": offsets,
        "times": [moment.astimezone(tz).isoformat() for moment in moments],
        "forecast_times": forecast_times,
        "hours_with_data": [h for h, has_data in enumerate(available_hours) if has_data],
        "points": [[round(lat, 4), round(lon, 4)] for lat, lon in points],
        "risk": risk,
        "wind_speed_mph": wind,
        "rain_in_per_hr": rain,
        "snow_in_per_hr": snow,
    }
