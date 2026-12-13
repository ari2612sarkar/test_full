"""Server-side validation of analysis requests."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from functools import lru_cache
from zoneinfo import ZoneInfo, available_timezones

from django.utils import timezone as dj_timezone
from rest_framework import serializers

from routing.services.analysis_service import AnalysisRequest
from routing.services.checkpoint_sampler import ALLOWED_INTERVALS_MILES

MAX_LOAD_WEIGHT_LB = Decimal("100000")
PAST_DEPARTURE_TOLERANCE = timedelta(hours=1)
MAX_DEPARTURE_AHEAD = timedelta(days=30)


@lru_cache(maxsize=1)
def _known_timezones() -> frozenset[str]:
    return frozenset(available_timezones())


class RouteAnalysisRequestSerializer(serializers.Serializer):
    origin = serializers.CharField(min_length=2, max_length=200, trim_whitespace=True)
    destination = serializers.CharField(min_length=2, max_length=200, trim_whitespace=True)
    departure_datetime = serializers.CharField(
        max_length=40,
        help_text=(
            "ISO 8601. A value without a UTC offset is interpreted as wall-clock time in "
            "`timezone`; a value with an offset is converted to `timezone`."
        ),
    )
    timezone = serializers.CharField(max_length=64, help_text="IANA timezone, e.g. America/Chicago.")
    load_weight_lb = serializers.DecimalField(
        max_digits=9,
        decimal_places=2,
        min_value=Decimal("1"),
        max_value=MAX_LOAD_WEIGHT_LB,
        help_text="Cargo weight in pounds (positive, finite).",
    )
    sampling_interval_miles = serializers.ChoiceField(choices=list(ALLOWED_INTERVALS_MILES))

    def validate_timezone(self, value: str) -> str:
        if value not in _known_timezones():
            raise serializers.ValidationError("Unknown timezone. Use an IANA name such as America/Chicago.")
        return value

    def validate(self, attrs: dict) -> dict:
        tz = ZoneInfo(attrs["timezone"])
        raw = attrs["departure_datetime"].strip()
        try:
            parsed = datetime.fromisoformat(raw)
        except ValueError as exc:
            raise serializers.ValidationError(
                {"departure_datetime": "Use ISO 8601 format, e.g. 2026-12-15T08:00."}
            ) from exc

        if parsed.tzinfo is None:
            departure = parsed.replace(tzinfo=tz)
            # Wall-clock times skipped by a DST change don't exist; reject rather than shift.
            round_trip = departure.astimezone(UTC).astimezone(tz)
            if round_trip.replace(tzinfo=None) != parsed:
                raise serializers.ValidationError(
                    {"departure_datetime": "This local time does not exist because of a clock change."}
                )
        else:
            departure = parsed.astimezone(tz)

        now = dj_timezone.now()
        if departure < now - PAST_DEPARTURE_TOLERANCE:
            raise serializers.ValidationError({"departure_datetime": "Departure time is in the past."})
        if departure > now + MAX_DEPARTURE_AHEAD:
            raise serializers.ValidationError(
                {"departure_datetime": "Departure must be within the next 30 days."}
            )
        if attrs["origin"].casefold() == attrs["destination"].casefold():
            raise serializers.ValidationError({"destination": "Destination must differ from origin."})

        attrs["departure"] = departure
        return attrs

    def to_analysis_request(self) -> AnalysisRequest:
        data = self.validated_data
        return AnalysisRequest(
            origin=data["origin"],
            destination=data["destination"],
            departure=data["departure"],
            timezone_name=data["timezone"],
            load_weight_lb=data["load_weight_lb"],
            sampling_interval_miles=int(data["sampling_interval_miles"]),
        )
