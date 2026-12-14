"""Weather and load risk classification — the single source of truth.

Thresholds come from the assessment's risk table. The table's ranges touch at
their boundaries (e.g. Rain "0.10–0.25" and "0.25–0.50"), so they are applied
as non-overlapping intervals: each boundary value belongs to the *higher*
band, except the Rain and Snow Severe bands whose upper bound is inclusive
(Rain 1.00 in/h is Severe, 1.01 is No Travel; Snow 3.0 in/h is Severe).

Wind (mph):   <25 Low | 25–<35 Moderate | 35–<45 High | 45–<55 Severe | >=55 No Travel
Rain (in/h):  <0.10 Low | 0.10–<0.25 Moderate | 0.25–<0.50 High | 0.50–1.00 Severe | >1.00 No Travel
Snow (in/h):  <0.5 Low | 0.5–<1.0 Moderate | 1.0–<2.0 High | 2.0–3.0 Severe | >3.0 No Travel

Load rules are additional overrides on wind exposure and never lower a level:
  wind >= 55 mph                      -> No Travel (any load)
  45 <= wind < 55 mph and load > 30,000 lb -> No Travel
  35 <= wind < 45 mph and load > 40,000 lb -> Severe

A checkpoint's risk is the worst of wind, rain, snow, and any load override.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from enum import IntEnum

from routing.services.weather_provider import HourlyWeather


class RiskLevel(IntEnum):
    LOW = 0
    MODERATE = 1
    HIGH = 2
    SEVERE = 3
    NO_TRAVEL = 4

    @property
    def label(self) -> str:
        return _LABELS[self]


_LABELS = {
    RiskLevel.LOW: "Low",
    RiskLevel.MODERATE: "Moderate",
    RiskLevel.HIGH: "High",
    RiskLevel.SEVERE: "Severe",
    RiskLevel.NO_TRAVEL: "No Travel",
}


@dataclass(frozen=True)
class Band:
    level: RiskLevel
    upper: Decimal | None  # None = unbounded
    upper_inclusive: bool = False

    def contains(self, value: Decimal) -> bool:
        if self.upper is None:
            return True
        return value <= self.upper if self.upper_inclusive else value < self.upper


WIND_BANDS_MPH: tuple[Band, ...] = (
    Band(RiskLevel.LOW, Decimal("25")),
    Band(RiskLevel.MODERATE, Decimal("35")),
    Band(RiskLevel.HIGH, Decimal("45")),
    Band(RiskLevel.SEVERE, Decimal("55")),
    Band(RiskLevel.NO_TRAVEL, None),
)

RAIN_BANDS_IN_PER_HR: tuple[Band, ...] = (
    Band(RiskLevel.LOW, Decimal("0.10")),
    Band(RiskLevel.MODERATE, Decimal("0.25")),
    Band(RiskLevel.HIGH, Decimal("0.50")),
    Band(RiskLevel.SEVERE, Decimal("1.00"), upper_inclusive=True),
    Band(RiskLevel.NO_TRAVEL, None),
)

SNOW_BANDS_IN_PER_HR: tuple[Band, ...] = (
    Band(RiskLevel.LOW, Decimal("0.5")),
    Band(RiskLevel.MODERATE, Decimal("1.0")),
    Band(RiskLevel.HIGH, Decimal("2.0")),
    Band(RiskLevel.SEVERE, Decimal("3.0"), upper_inclusive=True),
    Band(RiskLevel.NO_TRAVEL, None),
)


@dataclass(frozen=True)
class LoadRule:
    id: str
    description: str
    min_wind_mph: Decimal
    max_wind_mph: Decimal | None  # exclusive
    min_load_lb_exclusive: Decimal  # rule applies when load is strictly greater
    level: RiskLevel

    def applies(self, wind_mph: Decimal, load_lb: Decimal) -> bool:
        in_wind_range = wind_mph >= self.min_wind_mph and (
            self.max_wind_mph is None or wind_mph < self.max_wind_mph
        )
        return in_wind_range and load_lb > self.min_load_lb_exclusive


LOAD_RULES: tuple[LoadRule, ...] = (
    LoadRule(
        id="wind_55_any_load",
        description="Wind ≥ 55 mph: No Travel for any load",
        min_wind_mph=Decimal("55"),
        max_wind_mph=None,
        min_load_lb_exclusive=Decimal("0"),
        level=RiskLevel.NO_TRAVEL,
    ),
    LoadRule(
        id="wind_45_55_load_over_30000",
        description="Wind 45 to < 55 mph with load over 30,000 lb: No Travel",
        min_wind_mph=Decimal("45"),
        max_wind_mph=Decimal("55"),
        min_load_lb_exclusive=Decimal("30000"),
        level=RiskLevel.NO_TRAVEL,
    ),
    LoadRule(
        id="wind_35_45_load_over_40000",
        description="Wind 35 to < 45 mph with load over 40,000 lb: Severe",
        min_wind_mph=Decimal("35"),
        max_wind_mph=Decimal("45"),
        min_load_lb_exclusive=Decimal("40000"),
        level=RiskLevel.SEVERE,
    ),
)


def classify(value: Decimal, bands: tuple[Band, ...]) -> RiskLevel:
    if value < 0:
        raise ValueError("Weather measurements cannot be negative")
    for band in bands:
        if band.contains(value):
            return band.level
    raise AssertionError("Bands must end with an unbounded band")  # pragma: no cover


def classify_wind(mph: Decimal) -> RiskLevel:
    return classify(mph, WIND_BANDS_MPH)


def classify_rain(in_per_hr: Decimal) -> RiskLevel:
    return classify(in_per_hr, RAIN_BANDS_IN_PER_HR)


def classify_snow(in_per_hr: Decimal) -> RiskLevel:
    return classify(in_per_hr, SNOW_BANDS_IN_PER_HR)


def matching_load_rule(wind_mph: Decimal, load_lb: Decimal) -> LoadRule | None:
    """Return the most restrictive load rule that applies, if any."""

    matches = [rule for rule in LOAD_RULES if rule.applies(wind_mph, load_lb)]
    return max(matches, key=lambda rule: rule.level) if matches else None


@dataclass(frozen=True)
class RiskAssessment:
    """Risk at one checkpoint. ``level`` is None when weather is unavailable."""

    level: RiskLevel | None
    weather_level: RiskLevel | None  # worst of wind/rain/snow before load rules
    wind_level: RiskLevel | None
    load_adjusted_wind_level: RiskLevel | None
    rain_level: RiskLevel | None
    snow_level: RiskLevel | None
    load_rule: LoadRule | None
    drivers: tuple[str, ...]  # factors that set the final level: wind/rain/snow/load


UNKNOWN_ASSESSMENT = RiskAssessment(None, None, None, None, None, None, None, ())


def assess_checkpoint(weather: HourlyWeather | None, load_lb: Decimal) -> RiskAssessment:
    """Combine weather bands and load rules. Missing data is never treated as Low."""

    if weather is None or not weather.is_complete:
        return UNKNOWN_ASSESSMENT
    assert weather.wind_speed_mph is not None
    assert weather.rain_in_per_hr is not None
    assert weather.snow_in_per_hr is not None

    wind = classify_wind(weather.wind_speed_mph)
    rain = classify_rain(weather.rain_in_per_hr)
    snow = classify_snow(weather.snow_in_per_hr)
    weather_level = max(wind, rain, snow)

    rule = matching_load_rule(weather.wind_speed_mph, load_lb)
    adjusted_wind = max(wind, rule.level) if rule else wind
    final = max(weather_level, adjusted_wind)

    drivers = []
    if wind == final:
        drivers.append("wind")
    if rain == final:
        drivers.append("rain")
    if snow == final:
        drivers.append("snow")
    if rule is not None and rule.level == final and rule.level > wind:
        drivers.append("load")

    return RiskAssessment(
        level=final,
        weather_level=weather_level,
        wind_level=wind,
        load_adjusted_wind_level=adjusted_wind,
        rain_level=rain,
        snow_level=snow,
        load_rule=rule if rule and rule.level > wind else None,
        drivers=tuple(drivers),
    )


def _describe_bands(bands: tuple[Band, ...], unit: str) -> list[dict[str, str]]:
    """Human-readable ranges generated from the band definitions themselves."""

    described = []
    lower: Decimal | None = None
    lower_inclusive = True
    for band in bands:
        if lower is None:
            text = f"< {band.upper} {unit}"
        elif band.upper is None:
            text = f"{'≥' if lower_inclusive else '>'} {lower} {unit}"
        else:
            upper_op = "≤" if band.upper_inclusive else "<"
            lower_op = "" if lower_inclusive else "> "
            text = f"{lower_op}{lower} to {upper_op} {band.upper} {unit}"
        described.append({"level": band.level.name, "range": text})
        lower = band.upper
        lower_inclusive = not band.upper_inclusive
    return described


def risk_rules_metadata() -> dict:
    return {
        "levels": [{"key": level.name, "label": level.label, "score": int(level)} for level in RiskLevel],
        "wind_mph": _describe_bands(WIND_BANDS_MPH, "mph"),
        "rain_in_per_hr": _describe_bands(RAIN_BANDS_IN_PER_HR, "in/h"),
        "snow_in_per_hr": _describe_bands(SNOW_BANDS_IN_PER_HR, "in/h"),
        "load_rules": [
            {"id": rule.id, "description": rule.description, "level": rule.level.name} for rule in LOAD_RULES
        ],
    }
