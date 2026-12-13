from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import httpx
import pytest
import respx

from routing.exceptions import (
    LocationNotFound,
    NoRouteFound,
    ProviderError,
    ProviderNotConfigured,
    ProviderUnavailable,
    RouteTooLong,
)
from routing.services.geocoding import NominatimGeocoder, parse_coordinate_input
from routing.services.route_provider import (
    OsrmRouteProvider,
    ValhallaRouteProvider,
    get_route_provider,
)
from routing.services.weather_provider import (
    REASON_BEYOND_HORIZON,
    REASON_INCOMPLETE,
    REASON_PROVIDER_ERROR,
    REASON_RATE_LIMITED,
    OpenMeteoProvider,
    PointForecast,
    forecast_hour_for,
    lookup_weather,
)
from routing.tests.factories import encode_polyline, valhalla_trip

VALHALLA = "https://valhalla.test"
OSRM = "https://osrm.test"
NOMINATIM = "https://nominatim.test"
OPEN_METEO = "https://open-meteo.test"


class TestGeocoding:
    def test_coordinate_input_bypasses_provider(self):
        place = parse_coordinate_input(" 41.8781 , -87.6298 ")
        assert place is not None
        assert (place.lat, place.lon) == (41.8781, -87.6298)
        assert parse_coordinate_input("91, 10") is None
        assert parse_coordinate_input("Chicago, IL") is None

    @respx.mock
    def test_nominatim_result_and_caching(self):
        route = respx.get(f"{NOMINATIM}/search").mock(
            return_value=httpx.Response(
                200,
                json=[
                    {
                        "lat": "41.8755616",
                        "lon": "-87.6244212",
                        "name": "Chicago",
                        "address": {"state": "Illinois", "ISO3166-2-lvl4": "US-IL", "country_code": "us"},
                        "display_name": "Chicago, Cook County, Illinois, United States",
                    }
                ],
            )
        )
        geocoder = NominatimGeocoder(base_url=NOMINATIM)
        first = geocoder.geocode("Chicago, IL", field="origin")
        second = geocoder.geocode("  chicago,   il ", field="origin")
        assert first.label == "Chicago, IL, US"
        assert (second.lat, second.lon) == (41.8755616, -87.6244212)
        assert route.call_count == 1
        assert route.calls[0].request.headers["User-Agent"].startswith("weather-aware-truck-routing")

    @respx.mock
    def test_not_found_names_the_field(self):
        respx.get(f"{NOMINATIM}/search").mock(return_value=httpx.Response(200, json=[]))
        with pytest.raises(LocationNotFound) as excinfo:
            NominatimGeocoder(base_url=NOMINATIM).geocode("Nowhere-ville 123", field="destination")
        assert excinfo.value.details == {"field": "destination"}


class TestValhalla:
    @respx.mock
    def test_parses_routes_and_builds_elapsed_profile_from_maneuvers(self):
        coords = [(0.0, 0.0), (0.0, 0.5), (0.0, 1.0), (0.0, 1.5)]
        # First maneuver (2 segments) is slow, second (1 segment) is fast.
        main = valhalla_trip(coords, [(0, 2, 3000.0, "Main St"), (2, 3, 500.0, "I 80"), (3, 3, 0.0, "")])
        alt = valhalla_trip(coords[:3], [(0, 2, 2000.0, "US 30"), (2, 2, 0.0, "")])
        request = respx.post(f"{VALHALLA}/route").mock(
            return_value=httpx.Response(200, json={"trip": main, "alternates": [{"trip": alt}]})
        )

        routes = ValhallaRouteProvider(base_url=VALHALLA).fetch_routes((0.0, 0.0), (0.0, 1.5))

        body = request.calls[0].request.read().decode()
        assert '"costing":"truck"' in body.replace(" ", "")
        assert '"alternates":2' in body.replace(" ", "")
        assert len(routes) == 2
        first = routes[0]
        assert first.coordinates[1] == (0.0, 0.5)  # polyline is lat,lon
        assert first.elapsed_seconds == pytest.approx((0, 1500, 3000, 3500))
        assert first.duration_s == 3500
        assert first.via == "Main St · I 80"

    @respx.mock
    @pytest.mark.parametrize(
        ("error_code", "expected"), [(442, NoRouteFound), (171, NoRouteFound), (154, RouteTooLong)]
    )
    def test_maps_provider_errors(self, error_code, expected):
        respx.post(f"{VALHALLA}/route").mock(
            return_value=httpx.Response(400, json={"error_code": error_code, "error": "x"})
        )
        with pytest.raises(expected):
            ValhallaRouteProvider(base_url=VALHALLA).fetch_routes((0.0, 0.0), (1.0, 1.0))

    @respx.mock
    def test_server_errors_are_retried_then_reported_unavailable(self):
        route = respx.post(f"{VALHALLA}/route").mock(return_value=httpx.Response(503))
        with pytest.raises(ProviderUnavailable):
            ValhallaRouteProvider(base_url=VALHALLA).fetch_routes((0.0, 0.0), (1.0, 1.0))
        assert route.call_count == 3

    @respx.mock
    def test_timeout_is_retried(self):
        coords = [(0.0, 0.0), (0.0, 1.0)]
        route = respx.post(f"{VALHALLA}/route").mock(
            side_effect=[
                httpx.ReadTimeout("slow"),
                httpx.Response(200, json={"trip": valhalla_trip(coords, [(0, 1, 100.0, "")])}),
            ]
        )
        routes = ValhallaRouteProvider(base_url=VALHALLA).fetch_routes((0.0, 0.0), (0.0, 1.0))
        assert len(routes) == 1
        assert route.call_count == 2

    @respx.mock
    def test_malformed_trips_are_discarded(self):
        coords = [(0.0, 0.0), (0.0, 1.0)]
        good = valhalla_trip(coords, [(0, 1, 100.0, "")])
        bad = {"legs": [{"shape": "???", "maneuvers": []}], "summary": {"length": 1, "time": 1}}
        respx.post(f"{VALHALLA}/route").mock(
            return_value=httpx.Response(200, json={"trip": good, "alternates": [{"trip": bad}]})
        )
        assert len(ValhallaRouteProvider(base_url=VALHALLA).fetch_routes((0, 0), (0, 1))) == 1

    @respx.mock
    def test_only_malformed_trips_is_a_provider_error(self):
        respx.post(f"{VALHALLA}/route").mock(return_value=httpx.Response(200, json={"trip": {}}))
        with pytest.raises(ProviderError):
            ValhallaRouteProvider(base_url=VALHALLA).fetch_routes((0, 0), (0, 1))


class TestOsrm:
    @respx.mock
    def test_lon_lat_order_and_segment_annotations(self):
        coords = [(10.0, 20.0), (10.0, 20.5), (10.0, 21.0)]
        payload = {
            "code": "Ok",
            "routes": [
                {
                    "geometry": encode_polyline(coords, 6),
                    "distance": 110_000.0,
                    "duration": 4000.0,
                    "legs": [{"summary": "A1", "annotation": {"duration": [1000.0, 3000.0]}}],
                }
            ],
        }
        request = respx.get(url__startswith=f"{OSRM}/route/v1/driving/").mock(
            return_value=httpx.Response(200, json=payload)
        )
        routes = OsrmRouteProvider(base_url=OSRM).fetch_routes((10.0, 20.0), (10.0, 21.0))
        assert "/20.000000,10.000000;21.000000,10.000000" in str(request.calls[0].request.url)
        assert routes[0].coordinates[0] == (10.0, 20.0)
        assert routes[0].elapsed_seconds == pytest.approx((0, 1000, 4000))

    @respx.mock
    def test_no_route(self):
        respx.get(url__startswith=f"{OSRM}/").mock(return_value=httpx.Response(400, json={"code": "NoRoute"}))
        with pytest.raises(NoRouteFound):
            OsrmRouteProvider(base_url=OSRM).fetch_routes((0, 0), (1, 1))


def test_unknown_routing_provider_is_a_configuration_error(settings):
    settings.ROUTING_PROVIDER = "acme"
    with pytest.raises(ProviderNotConfigured):
        get_route_provider()


def open_meteo_location(start: datetime, count: int, *, wind=10.0, rain=0.0, showers=0.0, snow=0.0):
    times = [int((start + timedelta(hours=i)).timestamp()) for i in range(count)]
    return {
        "hourly_units": {
            "time": "unixtime",
            "wind_speed_10m": "km/h",
            "rain": "mm",
            "showers": "mm",
            "snowfall": "cm",
        },
        "hourly": {
            "time": times,
            "wind_speed_10m": [wind] * count,
            "rain": [rain] * count,
            "showers": [showers] * count,
            "snowfall": [snow] * count,
        },
    }


class TestOpenMeteo:
    NOW = datetime(2026, 12, 13, 21, 30, tzinfo=UTC)
    START = datetime(2026, 12, 14, 6, 0, tzinfo=UTC)

    def provider(self, api_key=""):
        return OpenMeteoProvider(base_url=OPEN_METEO, api_key=api_key)

    def test_forecast_hour_policy(self):
        assert forecast_hour_for(datetime(2026, 1, 1, 10, 0, tzinfo=UTC)) == datetime(
            2026, 1, 1, 10, tzinfo=UTC
        )
        assert forecast_hour_for(datetime(2026, 1, 1, 10, 0, 1, tzinfo=UTC)) == datetime(
            2026, 1, 1, 11, tzinfo=UTC
        )
        assert forecast_hour_for(datetime(2026, 1, 1, 10, 59, tzinfo=UTC)) == datetime(
            2026, 1, 1, 11, tzinfo=UTC
        )

    @respx.mock
    def test_batched_multi_location_request_with_unit_conversion(self):
        def respond(request):
            count = len(request.url.params["latitude"].split(","))
            body = [
                open_meteo_location(self.START, 25, wind=40.2336, rain=2.0, showers=0.54, snow=1.27)
            ] * count
            return httpx.Response(200, json=body if count > 1 else body[0])

        route = respx.get(f"{OPEN_METEO}/v1/forecast").mock(side_effect=respond)
        points = [(41.0 + i * 0.1, -87.0) for i in range(3)]
        batch = self.provider().fetch_hourly(
            points, self.START, self.START + timedelta(hours=24), now=self.NOW
        )

        assert route.call_count == 1
        params = route.calls[0].request.url.params
        assert params["latitude"] == "41.00,41.10,41.20"
        assert params["start_hour"] == "2026-12-14T06:00"
        assert params["end_hour"] == "2026-12-15T06:00"
        assert params["wind_speed_unit"] == "kmh" and params["precipitation_unit"] == "mm"
        lookup = lookup_weather(batch.forecasts[0], self.START + timedelta(minutes=30), batch.coverage_end)
        assert lookup.unavailable_reason is None
        assert lookup.forecast_time == self.START + timedelta(hours=1)
        assert lookup.weather.wind_speed_mph == Decimal("25")
        assert lookup.weather.rain_in_per_hr == Decimal("0.1")  # (2.0 + 0.54) mm
        assert lookup.weather.snow_in_per_hr == Decimal("0.5")

    @respx.mock
    def test_large_requests_are_chunked_and_cached(self):
        def respond(request):
            count = len(request.url.params["latitude"].split(","))
            return httpx.Response(200, json=[open_meteo_location(self.START, 3)] * count)

        route = respx.get(f"{OPEN_METEO}/v1/forecast").mock(side_effect=respond)
        points = [(30.0 + i * 0.05, -90.0) for i in range(120)]
        end = self.START + timedelta(hours=2)
        self.provider().fetch_hourly(points, self.START, end, now=self.NOW)
        assert route.call_count == 3  # 50 + 50 + 20
        self.provider().fetch_hourly(points, self.START, end, now=self.NOW)
        assert route.call_count == 3  # served from cache

    @respx.mock
    def test_rate_limit_marks_points_unavailable(self):
        route = respx.get(f"{OPEN_METEO}/v1/forecast").mock(
            return_value=httpx.Response(429, json={"error": True, "reason": "limit"})
        )
        batch = self.provider().fetch_hourly([(41.0, -87.0)], self.START, self.START, now=self.NOW)
        assert route.call_count == OpenMeteoProvider.RETRY_POLICY.attempts
        assert batch.forecasts[0].series is None
        assert batch.forecasts[0].unavailable_reason == REASON_RATE_LIMITED
        assert batch.failure_reasons == {REASON_RATE_LIMITED}

    @respx.mock
    def test_unexpected_units_are_rejected(self):
        location = open_meteo_location(self.START, 2)
        location["hourly_units"]["snowfall"] = "inch"
        respx.get(f"{OPEN_METEO}/v1/forecast").mock(return_value=httpx.Response(200, json=location))
        batch = self.provider().fetch_hourly([(41.0, -87.0)], self.START, self.START, now=self.NOW)
        assert batch.forecasts[0].unavailable_reason == REASON_PROVIDER_ERROR

    @respx.mock
    def test_null_values_are_incomplete_not_zero(self):
        location = open_meteo_location(self.START, 2)
        location["hourly"]["snowfall"] = [None, None]
        respx.get(f"{OPEN_METEO}/v1/forecast").mock(return_value=httpx.Response(200, json=location))
        batch = self.provider().fetch_hourly([(41.0, -87.0)], self.START, self.START, now=self.NOW)
        lookup = lookup_weather(batch.forecasts[0], self.START, batch.coverage_end)
        assert lookup.unavailable_reason == REASON_INCOMPLETE

    @respx.mock
    def test_window_is_clipped_to_forecast_horizon(self):
        def respond(request):
            return httpx.Response(200, json=open_meteo_location(self.START, 1))

        route = respx.get(f"{OPEN_METEO}/v1/forecast").mock(side_effect=respond)
        provider = self.provider()
        horizon = provider.coverage_end(self.NOW)
        assert horizon == datetime(2026, 12, 28, 23, tzinfo=UTC)
        provider.fetch_hourly(
            [(41.0, -87.0)], horizon - timedelta(hours=5), horizon + timedelta(days=2), now=self.NOW
        )
        assert route.calls[0].request.url.params["end_hour"] == "2026-12-28T23:00"

    def test_entirely_beyond_horizon_makes_no_request(self):
        start = datetime(2027, 1, 5, tzinfo=UTC)
        with respx.mock(assert_all_called=False) as mock:
            route = mock.get(f"{OPEN_METEO}/v1/forecast")
            batch = self.provider().fetch_hourly([(41.0, -87.0)], start, start, now=self.NOW)
            assert route.call_count == 0
        lookup = lookup_weather(batch.forecasts[0], start, batch.coverage_end)
        assert lookup.unavailable_reason == REASON_BEYOND_HORIZON

    @respx.mock
    def test_api_key_is_sent_when_configured(self):
        route = respx.get(f"{OPEN_METEO}/v1/forecast").mock(
            return_value=httpx.Response(200, json=open_meteo_location(self.START, 1))
        )
        self.provider(api_key="secret-key").fetch_hourly(
            [(41.0, -87.0)], self.START, self.START, now=self.NOW
        )
        assert route.calls[0].request.url.params["apikey"] == "secret-key"

    def test_lookup_missing_series(self):
        lookup = lookup_weather(PointForecast(None, None), self.START, self.START + timedelta(days=1))
        assert lookup.weather is None
        assert lookup.unavailable_reason == REASON_PROVIDER_ERROR
