from __future__ import annotations

from decimal import Decimal

import pytest

from routing.services.risk_engine import (
    RiskLevel,
    assess_checkpoint,
    classify_rain,
    classify_snow,
    classify_wind,
)
from routing.services.units import cm_to_inches, kmh_to_mph, mm_to_inches
from routing.tests.factories import weather

L, M, H, S, N = (
    RiskLevel.LOW,
    RiskLevel.MODERATE,
    RiskLevel.HIGH,
    RiskLevel.SEVERE,
    RiskLevel.NO_TRAVEL,
)


@pytest.mark.parametrize(
    ("mph", "expected"),
    [
        ("0", L),
        ("24.99", L),
        ("25", M),
        ("34.99", M),
        ("35", H),
        ("44.99", H),
        ("45", S),
        ("54.99", S),
        ("55", N),
        ("80", N),
    ],
)
def test_wind_thresholds(mph, expected):
    assert classify_wind(Decimal(mph)) is expected


@pytest.mark.parametrize(
    ("inches", "expected"),
    [
        ("0", L),
        ("0.09", L),
        ("0.099", L),
        ("0.10", M),
        ("0.24", M),
        ("0.25", H),
        ("0.49", H),
        ("0.50", S),
        ("1.00", S),
        ("1.01", N),
    ],
)
def test_rain_thresholds(inches, expected):
    assert classify_rain(Decimal(inches)) is expected


@pytest.mark.parametrize(
    ("inches", "expected"),
    [
        ("0", L),
        ("0.49", L),
        ("0.50", M),
        ("0.99", M),
        ("1.00", H),
        ("1.99", H),
        ("2.00", S),
        ("3.00", S),
        ("3.01", N),
    ],
)
def test_snow_thresholds(inches, expected):
    assert classify_snow(Decimal(inches)) is expected


def test_negative_measurements_are_rejected():
    with pytest.raises(ValueError):
        classify_wind(Decimal("-1"))


@pytest.mark.parametrize(
    ("wind", "load", "expected", "rule"),
    [
        ("45", "30000", S, None),
        ("45", "30001", N, "wind_45_55_load_over_30000"),
        ("54.99", "30000.01", N, "wind_45_55_load_over_30000"),
        ("35", "40000", H, None),
        ("35", "40001", S, "wind_35_45_load_over_40000"),
        ("44.99", "45000", S, "wind_35_45_load_over_40000"),
        ("34.99", "79000", M, None),
        ("55", "1", N, None),  # already No Travel by wind alone
        ("55", "80000", N, None),
        ("60", "15000", N, None),
    ],
)
def test_load_rules(wind, load, expected, rule):
    assessment = assess_checkpoint(weather(wind=wind), Decimal(load))
    assert assessment.level is expected
    assert (assessment.load_rule.id if assessment.load_rule else None) == rule


def test_load_rule_raises_wind_but_reports_weather_only_level():
    assessment = assess_checkpoint(weather(wind="46"), Decimal("35000"))
    assert assessment.wind_level is S
    assert assessment.load_adjusted_wind_level is N
    assert assessment.weather_level is S
    assert assessment.level is N
    assert "load" in assessment.drivers


def test_rain_and_snow_are_not_downgraded_by_calm_wind():
    assessment = assess_checkpoint(weather(wind="5", rain="0.6"), Decimal("10000"))
    assert assessment.level is S
    assert assessment.drivers == ("rain",)

    assessment = assess_checkpoint(weather(wind="5", snow="3.5"), Decimal("10000"))
    assert assessment.level is N
    assert assessment.drivers == ("snow",)


def test_worst_factor_wins_when_load_rule_is_lower_than_precipitation():
    # Load rule gives Severe for wind, but rain is No Travel.
    assessment = assess_checkpoint(weather(wind="40", rain="1.2"), Decimal("45000"))
    assert assessment.level is N
    assert assessment.load_adjusted_wind_level is S
    assert assessment.drivers == ("rain",)


def test_missing_weather_is_unknown_not_low():
    assert assess_checkpoint(None, Decimal("30000")).level is None
    incomplete = weather()
    incomplete = type(incomplete)(incomplete.time, Decimal("10"), None, Decimal("0"))
    assert assess_checkpoint(incomplete, Decimal("30000")).level is None


class TestUnitConversionPrecision:
    """Exact boundary values must survive unit conversion."""

    def test_rain_mm_boundary(self):
        assert mm_to_inches(2.54) == Decimal("0.1")
        assert classify_rain(mm_to_inches(2.54)) is M
        assert classify_rain(mm_to_inches(25.4)) is S
        assert classify_rain(mm_to_inches(25.5)) is N

    def test_snow_cm_boundary(self):
        assert cm_to_inches(2.54) == Decimal("1")
        assert classify_snow(cm_to_inches(1.27)) is M
        assert classify_snow(cm_to_inches(7.62)) is S

    def test_wind_kmh_boundary(self):
        assert kmh_to_mph(40.2336) == Decimal("25")
        assert classify_wind(kmh_to_mph(40.2336)) is M
        assert classify_wind(kmh_to_mph(88.51392)) is N
