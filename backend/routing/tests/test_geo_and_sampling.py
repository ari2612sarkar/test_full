from __future__ import annotations

import itertools
import math

import pytest

from routing.services.checkpoint_sampler import sample_checkpoints
from routing.services.geo import (
    METERS_PER_MILE,
    cumulative_distances_m,
    decode_polyline,
    haversine_m,
    interpolate,
    simplify,
)
from routing.services.route_provider import build_route
from routing.tests.factories import EQUATOR_DEGREE_M, equator_route, route_from

MILES_PER_DEGREE = EQUATOR_DEGREE_M / METERS_PER_MILE  # ≈ 69.09 mi


class TestGeoPrimitives:
    def test_haversine_one_degree_on_equator(self):
        assert haversine_m((0, 0), (0, 1)) == pytest.approx(EQUATOR_DEGREE_M, rel=1e-9)

    def test_haversine_known_city_pair(self):
        # Chicago -> New York is ~1,145 km great-circle.
        assert haversine_m((41.8781, -87.6298), (40.7128, -74.0060)) / 1000 == pytest.approx(1145, abs=5)

    def test_decode_polyline_reference_example(self):
        # Reference example from the encoded polyline algorithm documentation.
        coords = decode_polyline("_p~iF~ps|U_ulLnnqC_mqNvxq`@", 5)
        assert coords == [(38.5, -120.2), (40.7, -120.95), (43.252, -126.453)]

    def test_decode_polyline_precision_6(self):
        coords = decode_polyline("_izlhA~rlgdF_{geC~ywl@_kwzCn`{nI", 6)
        assert coords == [(38.5, -120.2), (40.7, -120.95), (43.252, -126.453)]

    def test_truncated_polyline_rejected(self):
        with pytest.raises(ValueError):
            decode_polyline("_p~iF~ps|U_ulL", 5)

    def test_interpolate_across_antimeridian_takes_short_way(self):
        lat, lon = interpolate((0.0, 179.0), (0.0, -179.0), 0.5)
        assert lat == pytest.approx(0.0)
        assert abs(lon) == pytest.approx(180.0)
        lat, lon = interpolate((0.0, 179.0), (0.0, -179.0), 0.75)
        assert lon == pytest.approx(-179.5)

    def test_simplify_keeps_endpoints_and_drops_collinear_points(self):
        coords = [(0.0, i / 100) for i in range(101)]
        assert simplify(coords, 1e-6) == [coords[0], coords[-1]]

    def test_simplify_keeps_corners(self):
        coords = [(0.0, 0.0), (0.0, 0.5), (0.0, 1.0), (0.5, 1.0), (1.0, 1.0)]
        assert simplify(coords, 1e-4) == [(0.0, 0.0), (0.0, 1.0), (1.0, 1.0)]


class TestCheckpointSampling:
    def test_includes_origin_destination_and_interval_points(self):
        route = equator_route(degrees=1.0)  # ≈ 69.09 mi
        checkpoints = sample_checkpoints(route, 25)
        assert [round(c.distance_miles, 2) for c in checkpoints] == [0, 25, 50, round(MILES_PER_DEGREE, 2)]
        assert [c.kind for c in checkpoints] == ["origin", "checkpoint", "checkpoint", "destination"]
        assert checkpoints[0].position == (0.0, 0.0)
        assert checkpoints[-1].position == (0.0, 1.0)

    @pytest.mark.parametrize("interval", [10, 25, 50])
    def test_positions_follow_road_distance(self, interval):
        route = equator_route(degrees=3.0, points=31)
        for checkpoint in sample_checkpoints(route, interval)[:-1]:
            expected_lon = checkpoint.distance_miles / MILES_PER_DEGREE
            assert checkpoint.position[0] == pytest.approx(0.0)
            assert checkpoint.position[1] == pytest.approx(expected_lon, abs=1e-9)

    @pytest.mark.parametrize(("interval", "expected_count"), [(10, 22), (25, 10), (50, 6)])
    def test_checkpoint_count_per_interval(self, interval, expected_count):
        route = equator_route(degrees=3.0, points=31)  # ≈ 207.3 mi
        assert len(sample_checkpoints(route, interval)) == expected_count

    def test_final_partial_interval(self):
        route = equator_route(degrees=1.0)
        checkpoints = sample_checkpoints(route, 50)
        assert [round(c.distance_miles, 2) for c in checkpoints] == [0, 50, round(MILES_PER_DEGREE, 2)]
        final_gap = checkpoints[-1].distance_miles - checkpoints[-2].distance_miles
        assert 0 < final_gap < 50

    def test_short_route_has_only_endpoints(self):
        route = equator_route(degrees=0.05, points=3)  # ≈ 3.5 mi
        checkpoints = sample_checkpoints(route, 10)
        assert [c.kind for c in checkpoints] == ["origin", "destination"]

    def test_no_sliver_checkpoint_right_before_destination(self):
        # Route of exactly 50.02 mi must not produce a checkpoint at 50 and another at 50.02.
        degrees = 50.02 / MILES_PER_DEGREE
        checkpoints = sample_checkpoints(equator_route(degrees=degrees), 25)
        assert [round(c.distance_miles, 2) for c in checkpoints] == [0, 25, 50.02]

    def test_dense_and_sparse_geometry_give_same_positions(self):
        sparse = sample_checkpoints(equator_route(degrees=2.0, points=3), 10)
        dense = sample_checkpoints(equator_route(degrees=2.0, points=4001), 10)
        assert len(sparse) == len(dense)
        for a, b in zip(sparse, dense, strict=True):
            assert a.position[1] == pytest.approx(b.position[1], abs=1e-9)

    def test_vertex_index_is_not_assumed_to_be_distance(self):
        # Uneven vertex spacing: 1 short segment then 1 long one.
        coords = [(0.0, 0.0), (0.0, 0.01), (0.0, 1.0)]
        checkpoints = sample_checkpoints(route_from(coords), 25)
        assert checkpoints[1].position[1] == pytest.approx(25 / MILES_PER_DEGREE, abs=1e-9)

    def test_follows_bends_in_the_road(self):
        # An L-shaped road: 1 degree north then 1 degree east (~138 mi of road,
        # ~98 mi straight line). Checkpoint at 100 mi must be on the east leg.
        coords = [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0)]
        route = route_from(coords)
        checkpoint = next(c for c in sample_checkpoints(route, 50) if round(c.distance_miles) == 100)
        north_leg = haversine_m((0.0, 0.0), (1.0, 0.0)) / METERS_PER_MILE
        assert checkpoint.position[0] == pytest.approx(1.0)
        east_leg_degrees = (100 - north_leg) / (haversine_m((1.0, 0.0), (1.0, 1.0)) / METERS_PER_MILE)
        assert checkpoint.position[1] == pytest.approx(east_leg_degrees, abs=1e-6)

    def test_distances_are_scaled_to_provider_reported_length(self):
        coords = [(0.0, 0.0), (0.0, 1.0)]
        geometric = cumulative_distances_m(coords)[-1]
        route = build_route(coords, None, distance_m=geometric * 1.002, duration_s=3600)
        checkpoints = sample_checkpoints(route, 25)
        assert checkpoints[-1].distance_miles == pytest.approx(geometric * 1.002 / METERS_PER_MILE)

    def test_route_across_antimeridian(self):
        coords = [(-17.0, 178.5), (-17.0, 179.5), (-17.0, -179.5), (-17.0, -178.5)]
        checkpoints = sample_checkpoints(route_from(coords), 25)
        for checkpoint in checkpoints:
            lat, lon = checkpoint.position
            assert lat == pytest.approx(-17.0)
            assert lon >= 178.5 or lon <= -178.5  # never jumps across the globe

    def test_southern_and_western_hemisphere_route(self):
        coords = [(-33.0, -70.0), (-34.0, -70.5), (-35.0, -71.0)]
        checkpoints = sample_checkpoints(route_from(coords), 10)
        lats = [c.position[0] for c in checkpoints]
        assert lats == sorted(lats, reverse=True)
        assert all(-35.0 <= lat <= -33.0 for lat in lats)

    def test_invalid_interval(self):
        with pytest.raises(ValueError):
            sample_checkpoints(equator_route(1.0), 0)


class TestArrivalTimes:
    def test_elapsed_time_increases_and_ends_at_duration(self):
        route = equator_route(degrees=3.0, points=31, duration_s=4 * 3600)
        checkpoints = sample_checkpoints(route, 10)
        elapsed = [c.elapsed_seconds for c in checkpoints]
        assert elapsed[0] == 0
        assert elapsed[-1] == 4 * 3600
        assert all(b > a for a, b in itertools.pairwise(elapsed))

    def test_uses_segment_durations_not_constant_speed(self):
        # Two equal-length segments; the first takes 3x longer (urban vs highway).
        route = equator_route(degrees=2.0, points=3, duration_s=4000, segment_durations=[3000, 1000])
        half_miles = MILES_PER_DEGREE
        checkpoints = sample_checkpoints(route, 10)
        at_quarter = min(checkpoints, key=lambda c: abs(c.distance_miles - half_miles / 2))
        expected = 3000 * at_quarter.distance_miles / half_miles
        assert at_quarter.elapsed_seconds == pytest.approx(expected, rel=1e-9)
        beyond_half = next(c for c in checkpoints if c.distance_miles > half_miles)
        expected = 3000 + 1000 * (beyond_half.distance_miles - half_miles) / half_miles
        assert beyond_half.elapsed_seconds == pytest.approx(expected, rel=1e-9)

    def test_distance_proportional_fallback_without_segment_durations(self):
        route = equator_route(degrees=2.0, points=5, duration_s=7200)
        for checkpoint in sample_checkpoints(route, 25):
            share = checkpoint.distance_miles / (2 * MILES_PER_DEGREE)
            assert checkpoint.elapsed_seconds == pytest.approx(7200 * share, rel=1e-9)

    def test_profile_normalised_to_provider_duration(self):
        route = equator_route(degrees=1.0, points=3, duration_s=1000, segment_durations=[300, 300])
        assert route.elapsed_seconds == pytest.approx((0, 500, 1000))


class TestBuildRouteValidation:
    @pytest.mark.parametrize(
        ("coords", "distance", "duration"),
        [
            ([(0.0, 0.0)], 1000, 60),
            ([(0.0, 0.0), (91.0, 0.0)], 1000, 60),
            ([(0.0, 0.0), (math.nan, 0.0)], 1000, 60),
            ([(0.0, 0.0), (0.0, 1.0)], 0, 60),
            ([(0.0, 0.0), (0.0, 1.0)], 1000, 0),
            ([(0.0, 0.0), (0.0, 1.0)], 1000, math.inf),
            ([(0.0, 0.0), (0.0, 0.0)], 1000, 60),
        ],
    )
    def test_malformed_routes_rejected(self, coords, distance, duration):
        with pytest.raises(ValueError):
            build_route(coords, None, distance_m=distance, duration_s=duration)

    def test_bad_segment_durations_fall_back_to_distance_proportional(self):
        route = build_route([(0.0, 0.0), (0.0, 1.0), (0.0, 2.0)], [-5, 10], distance_m=1, duration_s=100)
        assert route.elapsed_seconds == pytest.approx((0, 50, 100))
