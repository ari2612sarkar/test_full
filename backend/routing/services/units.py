"""Unit conversions into the risk engine's internal units.

Conversions use ``Decimal`` built from the provider's decimal string so exact
threshold values survive conversion: 2.54 mm/h must become exactly 0.10 in/h
(binary floats give 0.09999…, which would misclassify a Moderate as Low).
"""

from __future__ import annotations

from decimal import Decimal

MM_PER_INCH = Decimal("25.4")
CM_PER_INCH = Decimal("2.54")
KM_PER_MILE = Decimal("1.609344")


def to_decimal(value: float | int | str | Decimal) -> Decimal:
    if isinstance(value, Decimal):
        return value
    if isinstance(value, float):
        # repr() gives the shortest string that round-trips, e.g. 2.54 -> "2.54".
        return Decimal(repr(value))
    return Decimal(value)


def kmh_to_mph(kmh: float | Decimal) -> Decimal:
    return to_decimal(kmh) / KM_PER_MILE


def mm_to_inches(mm: float | Decimal) -> Decimal:
    return to_decimal(mm) / MM_PER_INCH


def cm_to_inches(cm: float | Decimal) -> Decimal:
    return to_decimal(cm) / CM_PER_INCH
