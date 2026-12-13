"""Distance-weighted risk aggregation and route ranking.

Risk miles (nearest-checkpoint policy)
--------------------------------------
Each mile of road is attributed to the checkpoint nearest to it along the
route: checkpoint *i* covers the road from the midpoint with its previous
checkpoint to the midpoint with its next one (origin and destination cover
half an interval each). Every mile is counted exactly once, so the risk miles
of a route always add up to its length, and miles whose nearest checkpoint has
no forecast are reported as Unknown rather than Low.

Ranking (lexicographic, safety first)
-------------------------------------
1. Fewest No Travel miles (safety interpretation: No Travel is stricter than Severe)
2. Fewest Severe miles
3. Fewest High miles
4. Lowest distance-weighted average risk (Low=0 … No Travel=4, known miles only)
5. Shortest travel time

Values are compared at the precision shown to users (0.1 mi, 0.01 risk
points, whole minutes) so a displayed tie is a real tie. Routes without any
forecast coverage cannot be assessed and are never recommended.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from routing.services.risk_engine import RiskLevel


@dataclass(frozen=True)
class RouteRiskSummary:
    total_miles: float
    miles_by_level: dict[RiskLevel, float]
    unknown_miles: float
    average_risk: float | None  # None when no mile has a forecast
    worst_level: RiskLevel | None

    @property
    def known_miles(self) -> float:
        return self.total_miles - self.unknown_miles

    @property
    def coverage_ratio(self) -> float:
        return self.known_miles / self.total_miles if self.total_miles > 0 else 0.0

    def miles(self, level: RiskLevel) -> float:
        return self.miles_by_level.get(level, 0.0)


def coverage_miles(distances: Sequence[float]) -> list[float]:
    """Road miles attributed to each checkpoint (nearest-checkpoint policy)."""

    n = len(distances)
    if n == 0:
        return []
    if n == 1:
        return [0.0]
    covered = []
    for i in range(n):
        left = distances[0] if i == 0 else (distances[i - 1] + distances[i]) / 2
        right = distances[-1] if i == n - 1 else (distances[i] + distances[i + 1]) / 2
        covered.append(max(right - left, 0.0))
    return covered


def summarize_route_risk(distances: Sequence[float], levels: Sequence[RiskLevel | None]) -> RouteRiskSummary:
    if len(distances) != len(levels):
        raise ValueError("distances and levels must align")
    covered = coverage_miles(distances)
    miles_by_level = dict.fromkeys(RiskLevel, 0.0)
    unknown = 0.0
    weighted = 0.0
    for miles, level in zip(covered, levels, strict=True):
        if level is None:
            unknown += miles
        else:
            miles_by_level[level] += miles
            weighted += int(level) * miles
    known = sum(miles_by_level.values())
    known_levels = [level for level in levels if level is not None]
    return RouteRiskSummary(
        total_miles=sum(covered),
        miles_by_level=miles_by_level,
        unknown_miles=unknown,
        average_risk=(weighted / known) if known > 0 else None,
        worst_level=max(known_levels) if known_levels else None,
    )


@dataclass(frozen=True)
class RankingInput:
    route_id: str
    label: str
    summary: RouteRiskSummary
    duration_s: float


@dataclass(frozen=True)
class Criterion:
    key: str
    label: str
    comparative: str  # how the better value reads: "fewer", "lower", "shorter"
    value: Callable[[RankingInput], float]
    format: Callable[[float], str]


def _format_minutes(minutes: float) -> str:
    hours, mins = divmod(int(minutes), 60)
    return f"{hours} h {mins:02d} min" if hours else f"{mins} min"


CRITERIA: tuple[Criterion, ...] = (
    Criterion(
        "no_travel_miles",
        "No Travel miles",
        "fewer",
        lambda r: round(r.summary.miles(RiskLevel.NO_TRAVEL), 1),
        lambda v: f"{v:.1f} mi",
    ),
    Criterion(
        "severe_miles",
        "Severe miles",
        "fewer",
        lambda r: round(r.summary.miles(RiskLevel.SEVERE), 1),
        lambda v: f"{v:.1f} mi",
    ),
    Criterion(
        "high_miles",
        "High miles",
        "fewer",
        lambda r: round(r.summary.miles(RiskLevel.HIGH), 1),
        lambda v: f"{v:.1f} mi",
    ),
    Criterion(
        "average_risk",
        "average risk",
        "lower",
        lambda r: round(r.summary.average_risk or 0.0, 2),
        lambda v: f"{v:.2f} / 4",
    ),
    Criterion(
        "travel_time",
        "travel time",
        "shorter",
        lambda r: float(round(r.duration_s / 60)),
        _format_minutes,
    ),
)


@dataclass(frozen=True)
class RankedRoute:
    route_id: str
    rank: int
    values: dict[str, float]
    deciding_criterion: str | None  # criterion on which it lost to the winner
    explanation: str


@dataclass(frozen=True)
class RankingResult:
    status: str  # "recommended" | "insufficient_data"
    recommended_route_id: str | None
    ranked: list[RankedRoute]
    reasons: list[str]


def _sort_key(item: RankingInput) -> tuple[float, ...]:
    return tuple(criterion.value(item) for criterion in CRITERIA)


def rank_routes(candidates: Sequence[RankingInput]) -> RankingResult:
    assessable = [c for c in candidates if c.summary.average_risk is not None]
    unassessable = [c for c in candidates if c.summary.average_risk is None]

    # Python's sort is stable: exact ties keep the routing provider's order.
    ordered = sorted(assessable, key=_sort_key)
    ranked: list[RankedRoute] = []

    if not ordered:
        for position, candidate in enumerate(candidates, start=1):
            ranked.append(
                RankedRoute(
                    candidate.route_id,
                    position,
                    {c.key: c.value(candidate) for c in CRITERIA},
                    None,
                    "No forecast data is available for this route, so it cannot be assessed.",
                )
            )
        return RankingResult("insufficient_data", None, ranked, [])

    winner = ordered[0]
    for position, candidate in enumerate(ordered, start=1):
        values = {c.key: c.value(candidate) for c in CRITERIA}
        if candidate is winner:
            ranked.append(RankedRoute(candidate.route_id, position, values, None, "Recommended route."))
            continue
        deciding, text = _explain_loss(winner, candidate)
        ranked.append(RankedRoute(candidate.route_id, position, values, deciding, text))

    for offset, candidate in enumerate(unassessable, start=len(ordered) + 1):
        ranked.append(
            RankedRoute(
                candidate.route_id,
                offset,
                {c.key: c.value(candidate) for c in CRITERIA},
                None,
                "No forecast data is available for this route, so it was not ranked.",
            )
        )

    return RankingResult("recommended", winner.route_id, ranked, _winner_reasons(winner, ordered[1:]))


def _explain_loss(winner: RankingInput, other: RankingInput) -> tuple[str | None, str]:
    for criterion in CRITERIA:
        w, o = criterion.value(winner), criterion.value(other)
        if w != o:
            return criterion.key, (
                f"{winner.label} has {criterion.comparative} {criterion.label} "
                f"({criterion.format(w)} vs {criterion.format(o)})."
            )
    return None, f"Identical to {winner.label} on every criterion; the routing provider ranked it lower."


def _winner_reasons(winner: RankingInput, others: Sequence[RankingInput]) -> list[str]:
    """Walk the criteria in order, explaining how the winner separated from each rival."""

    if not others:
        return ["This is the only assessable route, so there were no alternatives to compare against."]
    reasons: list[str] = []
    remaining = list(others)
    for criterion in CRITERIA:
        if not remaining:
            break
        w = criterion.value(winner)
        beaten = [o for o in remaining if criterion.value(o) > w]
        tied = [o for o in remaining if criterion.value(o) == w]
        title = criterion.label[0].upper() + criterion.label[1:]
        sentence = f"{title}: {criterion.format(w)}"
        clauses = []
        if beaten:
            comparisons = ", ".join(f"{o.label} ({criterion.format(criterion.value(o))})" for o in beaten)
            clauses.append(f"{criterion.comparative} than {comparisons}")
        if tied:
            clauses.append(f"tied with {', '.join(o.label for o in tied)}")
        sentence += " — " + "; ".join(clauses)
        reasons.append(sentence + ".")
        remaining = tied
    if remaining:
        reasons.append(
            "Identical on every criterion to "
            + ", ".join(o.label for o in remaining)
            + "; the routing provider's preferred order breaks the tie."
        )
    return reasons
