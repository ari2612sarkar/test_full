"""API integration tests with mocked external providers (no network)."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import httpx
import pytest
import respx
from django.conf import settings
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework.throttling import ScopedRateThrottle

from routing.tests.factories import valhalla_trip

URL = "/api/v1/routes/analyze/"
ORIGIN = (41.88, -87.63)
DESTINATION = (42.33, -83.05)

# Three genuinely different synthetic corridors between the same endpoints.
ROUTE_A = [ORIGIN, (42.10, -85.30), DESTINATION]  # direct, calm weather
ROUTE_B = [ORIGIN, (43.00, -86.00), (43.00, -84.00), DESTINATION]  # north: damaging wind
ROUTE_C = [ORIGIN, (41.00, -86.00), (41.00, -84.00), DESTINATION]  # south: heavy rain


def departure_local(hours_ahead: int = 2) -> str:
    moment = timezone.now().astimezone(ZoneInfo("America/Chicago")) + timedelta(hours=hours_ahead)
    return moment.replace(minute=0, second=0, microsecond=0, tzinfo=None).isoformat()


def payload(**overrides):
    body = {
        "origin": "Chicago, IL",
        "destination": "Detroit, MI",
        "departure_datetime": departure_local(),
        "timezone": "America/Chicago",
        "load_weight_lb": 35000,
        "sampling_interval_miles": 25,
    }
    body.update(overrides)
    return body


def weather_for(lat: float) -> dict[str, float]:
    if lat >= 42.8:
        return {"wind": 80.0, "rain": 0.0, "snow": 0.0}  # 49.7 mph
    if lat <= 41.2:
        return {"wind": 15.0, "rain": 8.0, "snow": 0.0}  # 0.315 in/h
    return {"wind": 12.0, "rain": 0.0, "snow": 0.0}


def open_meteo_response(request: httpx.Request) -> httpx.Response:
    params = request.url.params
    start = datetime.fromisoformat(params["start_hour"]).replace(tzinfo=UTC)
    end = datetime.fromisoformat(params["end_hour"]).replace(tzinfo=UTC)
    count = int((end - start).total_seconds() // 3600) + 1
    times = [int((start + timedelta(hours=i)).timestamp()) for i in range(count)]
    locations = []
    for lat in (float(v) for v in params["latitude"].split(",")):
        w = weather_for(lat)
        locations.append(
            {
                "hourly_units": {"wind_speed_10m": "km/h", "rain": "mm", "showers": "mm", "snowfall": "cm"},
                "hourly": {
                    "time": times,
                    "wind_speed_10m": [w["wind"]] * count,
                    "rain": [w["rain"]] * count,
                    "showers": [0.0] * count,
                    "snowfall": [w["snow"]] * count,
                },
            }
        )
    return httpx.Response(200, json=locations if len(locations) > 1 else locations[0])


def nominatim_response(request: httpx.Request) -> httpx.Response:
    query = request.url.params["q"].lower()
    if "chicago" in query:
        lat, lon, name = *ORIGIN, "Chicago"
    elif "detroit" in query:
        lat, lon, name = *DESTINATION, "Detroit"
    else:
        return httpx.Response(200, json=[])
    return httpx.Response(
        200,
        json=[{"lat": str(lat), "lon": str(lon), "name": name, "address": {"country_code": "us"}}],
    )


def valhalla_payload(routes=(ROUTE_A, ROUTE_B, ROUTE_C), seconds=(14000.0, 16000.0, 15000.0)):
    trips = [
        valhalla_trip(
            coords, [(0, len(coords) - 1, t, f"I {90 + i}"), (len(coords) - 1, len(coords) - 1, 0, "")]
        )
        for i, (coords, t) in enumerate(zip(routes, seconds, strict=True))
    ]
    return {"trip": trips[0], "alternates": [{"trip": t} for t in trips[1:]]}


@pytest.fixture
def providers():
    with respx.mock(assert_all_called=False) as mock:
        mock.get(f"{settings.NOMINATIM_BASE_URL}/search").mock(side_effect=nominatim_response)
        valhalla = mock.post(f"{settings.VALHALLA_BASE_URL}/route").mock(
            return_value=httpx.Response(200, json=valhalla_payload())
        )
        weather = mock.get(f"{settings.OPEN_METEO_BASE_URL}/v1/forecast").mock(
            side_effect=open_meteo_response
        )
        yield {"valhalla": valhalla, "weather": weather}


@pytest.fixture
def client():
    return APIClient()


def post(client, body):
    return client.post(URL, data=json.dumps(body), content_type="application/json")


def test_health(client):
    response = client.get("/api/v1/health/")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_risk_rules_endpoint(client):
    rules = client.get("/api/v1/risk-rules/").json()
    assert rules["wind_mph"][0] == {"level": "LOW", "range": "< 25 mph"}
    assert len(rules["load_rules"]) == 3


class TestSuccessfulAnalysis:
    def test_full_response(self, client, providers):
        response = post(client, payload())
        assert response.status_code == 200, response.content
        data = response.json()

        assert data["analysis"]["returned_route_count"] == 3
        assert data["analysis"]["requested_route_count"] == 3
        assert data["analysis"]["departure"]["timezone"] == "America/Chicago"
        assert data["recommended_route_id"] == "route-a"
        assert data["recommendation"]["status"] == "recommended"
        assert data["warnings"] == []

        routes = {r["id"]: r for r in data["routes"]}
        a, b, c = routes["route-a"], routes["route-b"], routes["route-c"]
        assert a["risk_summary"]["overall_level"] == "LOW"
        assert b["risk_summary"]["miles_by_level"]["NO_TRAVEL"] > 0  # 49.7 mph + 35,000 lb
        assert c["risk_summary"]["miles_by_level"]["HIGH"] > 0
        assert c["risk_summary"]["miles_by_level"]["NO_TRAVEL"] == 0

        # Ranking: A (all low) < C (high miles) < B (no travel miles).
        order = [r["route_id"] for r in data["recommendation"]["ranking"]]
        assert order == ["route-a", "route-c", "route-b"]
        by_id = {r["route_id"]: r for r in data["recommendation"]["ranking"]}
        assert by_id["route-b"]["deciding_criterion"] == "no_travel_miles"
        assert by_id["route-c"]["deciding_criterion"] == "high_miles"

        for route in data["routes"]:
            miles = sum(route["risk_summary"]["miles_by_level"].values())
            assert miles == pytest.approx(route["distance_miles"], abs=0.05)
            checkpoints = route["checkpoints"]
            assert checkpoints[0]["kind"] == "origin" and checkpoints[-1]["kind"] == "destination"
            etas = [datetime.fromisoformat(cp["eta"]) for cp in checkpoints]
            assert etas == sorted(etas)
            assert checkpoints[-1]["eta"] == route["arrival_time"]
            for cp in checkpoints:
                assert cp["eta"].endswith(("-06:00", "-05:00"))
                assert cp["weather"]["status"] == "available"
                assert datetime.fromisoformat(cp["weather"]["forecast_time"]) >= datetime.fromisoformat(
                    cp["eta"]
                )

        heatmap = data["heatmap"]
        assert len(heatmap["hour_offsets"]) == 49
        assert len(heatmap["risk"]) == len(heatmap["points"])
        assert all(len(row) == 49 for row in heatmap["risk"])
        assert providers["weather"].call_count == 1  # one batched request for all routes

    def test_load_weight_changes_wind_risk(self, client, providers):
        light = post(client, payload(load_weight_lb=25000)).json()
        b = next(r for r in light["routes"] if r["id"] == "route-b")
        assert b["risk_summary"]["miles_by_level"]["NO_TRAVEL"] == 0
        assert b["risk_summary"]["miles_by_level"]["SEVERE"] > 0
        cp = next(c for c in b["checkpoints"] if c["risk"]["level"] == "SEVERE")
        assert cp["risk"]["load_rule"] is None

        heavy = post(client, payload(load_weight_lb=30001)).json()
        b = next(r for r in heavy["routes"] if r["id"] == "route-b")
        cp = next(c for c in b["checkpoints"] if c["risk"]["level"] == "NO_TRAVEL")
        assert cp["risk"]["wind_level"] == "SEVERE"
        assert cp["risk"]["load_adjusted_wind_level"] == "NO_TRAVEL"
        assert cp["risk"]["load_rule"]["id"] == "wind_45_55_load_over_30000"

    @pytest.mark.parametrize(("interval", "minimum"), [(10, 20), (25, 9), (50, 5)])
    def test_sampling_intervals(self, client, providers, interval, minimum):
        data = post(client, payload(sampling_interval_miles=interval)).json()
        route = data["routes"][0]
        gaps = [
            b["distance_miles"] - a["distance_miles"]
            for a, b in zip(route["checkpoints"], route["checkpoints"][1:], strict=False)
        ]
        assert len(route["checkpoints"]) >= minimum
        assert all(gap == pytest.approx(interval, abs=0.01) for gap in gaps[:-1])
        assert 0 < gaps[-1] <= interval + 0.01

    def test_naive_departure_is_wall_clock_in_selected_timezone(self, client, providers):
        local = departure_local(hours_ahead=30)
        data = post(client, payload(departure_datetime=local, timezone="America/New_York")).json()
        expected = datetime.fromisoformat(local).replace(tzinfo=ZoneInfo("America/New_York"))
        assert datetime.fromisoformat(data["analysis"]["departure"]["local"]) == expected
        assert data["analysis"]["departure"]["utc"].endswith("Z")

    def test_offset_departure_is_converted(self, client, providers):
        moment = (timezone.now() + timedelta(hours=5)).replace(microsecond=0)
        data = post(client, payload(departure_datetime=moment.isoformat(), timezone="America/Denver")).json()
        local = datetime.fromisoformat(data["analysis"]["departure"]["local"])
        assert local == moment
        assert local.utcoffset() in (timedelta(hours=-7), timedelta(hours=-6))

    def test_fewer_routes_are_reported_not_invented(self, client, providers):
        providers["valhalla"].mock(
            return_value=httpx.Response(200, json=valhalla_payload((ROUTE_A,), (14000.0,)))
        )
        data = post(client, payload()).json()
        assert data["analysis"]["returned_route_count"] == 1
        assert len(data["routes"]) == 1
        assert data["warnings"][0]["code"] == "fewer_routes_than_requested"


class TestValidation:
    @pytest.mark.parametrize(
        ("overrides", "field"),
        [
            ({"origin": ""}, "origin"),
            ({"destination": "x" * 201}, "destination"),
            ({"load_weight_lb": -5}, "load_weight_lb"),
            ({"load_weight_lb": 0}, "load_weight_lb"),
            ({"load_weight_lb": "NaN"}, "load_weight_lb"),
            ({"load_weight_lb": "Infinity"}, "load_weight_lb"),
            ({"load_weight_lb": "heavy"}, "load_weight_lb"),
            ({"load_weight_lb": 100001}, "load_weight_lb"),
            ({"sampling_interval_miles": 15}, "sampling_interval_miles"),
            ({"timezone": "Mars/Olympus"}, "timezone"),
            ({"departure_datetime": "tomorrow morning"}, "departure_datetime"),
            ({"departure_datetime": "2020-01-01T08:00"}, "departure_datetime"),
            ({"departure_datetime": "2027-03-14T02:30"}, "departure_datetime"),  # DST gap in Chicago
            ({"destination": "chicago, il"}, "destination"),
        ],
    )
    def test_invalid_input(self, client, overrides, field):
        response = post(client, payload(**overrides))
        assert response.status_code == 400
        body = response.json()["error"]
        assert body["code"] == "validation_error"
        assert field in body["fields"]

    def test_nan_literal_in_json_is_rejected(self, client):
        raw = json.dumps(payload()).replace('"load_weight_lb": 35000', '"load_weight_lb": NaN')
        response = client.post(URL, data=raw, content_type="application/json")
        assert response.status_code == 400

    def test_far_future_departure_rejected(self, client):
        far = (timezone.now() + timedelta(days=45)).strftime("%Y-%m-%dT%H:00")
        assert post(client, payload(departure_datetime=far)).status_code == 400

    def test_missing_fields(self, client):
        body = post(client, {}).json()["error"]
        assert set(body["fields"]) >= {"origin", "destination", "departure_datetime", "load_weight_lb"}

    def test_malformed_json_hides_parser_details(self, client):
        response = client.post(URL, data='{"origin": ', content_type="application/json")
        assert response.status_code == 400
        assert response.json() == {
            "error": {"code": "parse_error", "message": "The request body must be valid JSON."}
        }

    def test_unknown_url_returns_json_envelope(self, client):
        response = client.get("/api/v1/does-not-exist/")
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "not_found"

    def test_oversized_body_rejected(self, client):
        response = post(client, payload(origin="x" * 20_000))
        assert response.status_code == 413
        assert response.json()["error"]["code"] == "payload_too_large"

    def test_unknown_location(self, client, providers):
        response = post(client, payload(destination="Qwertyuiop Nowhere"))
        assert response.status_code == 422
        error = response.json()["error"]
        assert error["code"] == "location_not_found"
        assert error["field"] == "destination"


class TestProviderFailures:
    def test_routing_outage(self, client, providers):
        providers["valhalla"].mock(return_value=httpx.Response(503, json={"internal": "stack trace here"}))
        response = post(client, payload())
        assert response.status_code == 503
        assert response.json()["error"]["code"] == "provider_unavailable"
        assert "stack trace" not in response.content.decode()

    def test_no_route(self, client, providers):
        providers["valhalla"].mock(
            return_value=httpx.Response(400, json={"error_code": 442, "error": "No path could be found"})
        )
        response = post(client, payload())
        assert response.status_code == 422
        assert response.json()["error"]["code"] == "no_route_found"

    def test_weather_outage_returns_routes_with_unknown_risk(self, client, providers):
        providers["weather"].mock(return_value=httpx.Response(500))
        response = post(client, payload())
        assert response.status_code == 200
        data = response.json()
        codes = {w["code"] for w in data["warnings"]}
        assert {"weather_unavailable", "recommendation_unavailable"} <= codes
        assert data["recommended_route_id"] is None
        for route in data["routes"]:
            assert route["risk_summary"]["overall_level"] == "UNKNOWN"
            assert route["risk_summary"]["miles_by_level"]["LOW"] == 0
            assert all(cp["risk"]["level"] == "UNKNOWN" for cp in route["checkpoints"])

    def test_partial_weather_coverage(self, client, providers):
        def flaky(request):
            if any(float(v) >= 42.8 for v in request.url.params["latitude"].split(",")):
                return httpx.Response(500)
            return open_meteo_response(request)

        providers["weather"].mock(side_effect=flaky)
        data = post(client, payload(sampling_interval_miles=10)).json()
        codes = {w["code"] for w in data["warnings"]}
        assert "weather_partial" in codes
        assert data["recommended_route_id"] is not None
        assert any(
            cp["weather"]["status"] == "unavailable"
            and cp["weather"]["unavailable_reason"] == "provider_error"
            for route in data["routes"]
            for cp in route["checkpoints"]
        )

    def test_departure_near_forecast_horizon(self, client, providers):
        late = (timezone.now() + timedelta(days=15, hours=20)).astimezone(ZoneInfo("America/Chicago"))
        body = payload(departure_datetime=late.strftime("%Y-%m-%dT%H:00"))
        data = post(client, body).json()
        codes = {w["code"] for w in data["warnings"]}
        assert "beyond_forecast_horizon" in codes or "heatmap_beyond_forecast_horizon" in codes
        unavailable = [
            cp for r in data["routes"] for cp in r["checkpoints"] if cp["weather"]["status"] == "unavailable"
        ]
        assert all(cp["risk"]["level"] == "UNKNOWN" for cp in unavailable)

    def test_unsupported_provider_configuration(self, client, settings):
        settings.WEATHER_PROVIDER = "unknown"
        response = post(client, payload())
        assert response.status_code == 503
        assert response.json()["error"]["code"] == "provider_not_configured"


def test_analysis_is_throttled(client, providers, monkeypatch):
    monkeypatch.setattr(ScopedRateThrottle, "THROTTLE_RATES", {"route_analysis": "2/min"})
    statuses = [post(client, payload()).status_code for _ in range(3)]
    assert statuses == [200, 200, 429]
