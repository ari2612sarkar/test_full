from __future__ import annotations

import pytest

from routing.services.risk_engine import RiskLevel
from routing.services.route_ranker import (
    RankingInput,
    coverage_miles,
    rank_routes,
    summarize_route_risk,
)

L, M, H, S, N = (
    RiskLevel.LOW,
    RiskLevel.MODERATE,
    RiskLevel.HIGH,
    RiskLevel.SEVERE,
    RiskLevel.NO_TRAVEL,
)


def candidate(route_id, levels, duration_h=10.0, interval=10.0):
    distances = [i * interval for i in range(len(levels))]
    return RankingInput(
        route_id=route_id,
        label=f"Route {route_id}",
        summary=summarize_route_risk(distances, levels),
        duration_s=duration_h * 3600,
    )


class TestRiskMiles:
    def test_nearest_checkpoint_coverage(self):
        assert coverage_miles([0, 10, 20, 25]) == [5, 10, 7.5, 2.5]
        assert sum(coverage_miles([0, 10, 20, 25])) == 25

    def test_two_point_route(self):
        assert coverage_miles([0, 8]) == [4, 4]

    def test_summary_counts_miles_not_markers(self):
        summary = summarize_route_risk([0, 10, 20, 30], [L, S, S, L])
        assert summary.miles(S) == 20
        assert summary.miles(L) == 10
        assert summary.total_miles == 30
        assert summary.average_risk == pytest.approx(3 * 20 / 30)
        assert summary.worst_level is S

    def test_unknown_miles_are_not_low(self):
        summary = summarize_route_risk([0, 10, 20], [L, None, H])
        assert summary.unknown_miles == 10
        assert summary.miles(L) == 5
        assert summary.coverage_ratio == pytest.approx(0.5)
        # Average uses known miles only.
        assert summary.average_risk == pytest.approx((0 * 5 + 2 * 5) / 10)

    def test_all_unknown(self):
        summary = summarize_route_risk([0, 10], [None, None])
        assert summary.average_risk is None
        assert summary.worst_level is None


class TestRanking:
    def test_no_travel_miles_take_priority_over_everything(self):
        risky_fast = candidate("A", [L, N, L], duration_h=5)
        safe_slow = candidate("B", [S, S, S], duration_h=20)
        result = rank_routes([risky_fast, safe_slow])
        assert result.recommended_route_id == "B"
        assert result.ranked[1].deciding_criterion == "no_travel_miles"

    def test_severe_miles_before_high_miles(self):
        a = candidate("A", [L, S, L])
        b = candidate("B", [H, H, H])
        assert rank_routes([a, b]).recommended_route_id == "B"

    def test_high_miles_before_average_risk(self):
        a = candidate("A", [L, H, L])
        b = candidate("B", [M, M, M])
        c = candidate("C", [L, H, H])
        result = rank_routes([a, b, c])
        assert [r.route_id for r in result.ranked] == ["B", "A", "C"]
        assert result.ranked[1].deciding_criterion == "high_miles"

    def test_average_risk_tiebreak(self):
        a = candidate("A", [M, M, L], duration_h=8)
        b = candidate("B", [L, M, L], duration_h=12)
        result = rank_routes([a, b])
        assert result.recommended_route_id == "B"
        assert result.ranked[1].deciding_criterion == "average_risk"

    def test_duration_tiebreak(self):
        a = candidate("A", [L, M, L], duration_h=12)
        b = candidate("B", [L, M, L], duration_h=11)
        result = rank_routes([a, b])
        assert result.recommended_route_id == "B"
        assert result.ranked[1].deciding_criterion == "travel_time"
        assert "shorter travel time" in result.ranked[1].explanation

    def test_equal_routes_keep_provider_order(self):
        a = candidate("A", [L, L, L], duration_h=10)
        b = candidate("B", [L, L, L], duration_h=10)
        result = rank_routes([a, b])
        assert result.recommended_route_id == "A"
        assert result.ranked[1].deciding_criterion is None
        assert any("Identical on every criterion" in reason for reason in result.reasons)

    def test_tiny_float_differences_below_display_precision_are_ties(self):
        a = candidate("A", [L, L], duration_h=10)
        b = candidate("B", [L, L], duration_h=10 + 1 / 3600)  # one second slower
        assert rank_routes([a, b]).ranked[1].deciding_criterion is None

    def test_route_without_forecast_is_never_recommended(self):
        unknown = candidate("A", [None, None, None], duration_h=1)
        known = candidate("B", [S, S, S], duration_h=30)
        result = rank_routes([unknown, known])
        assert result.recommended_route_id == "B"
        assert result.ranked[-1].route_id == "A"

    def test_no_recommendation_without_any_forecast(self):
        result = rank_routes([candidate("A", [None, None]), candidate("B", [None, None])])
        assert result.status == "insufficient_data"
        assert result.recommended_route_id is None

    def test_reasons_reflect_actual_values(self):
        a = candidate("A", [L, S, L], duration_h=9)
        b = candidate("B", [L, H, L], duration_h=11)
        c = candidate("C", [L, H, L], duration_h=10)
        result = rank_routes([a, b, c])
        assert result.recommended_route_id == "C"
        assert result.reasons[0] == "No Travel miles: 0.0 mi — tied with Route B, Route A."
        assert result.reasons[1] == "Severe miles: 0.0 mi — fewer than Route A (10.0 mi); tied with Route B."
        assert result.reasons[-1] == "Travel time: 10 h 00 min — shorter than Route B (11 h 00 min)."

    def test_single_route(self):
        result = rank_routes([candidate("A", [L, M])])
        assert result.recommended_route_id == "A"
        assert "only assessable route" in result.reasons[0]
