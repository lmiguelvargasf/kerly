from decimal import Decimal

from backend.apps.meals.recommendation.geo import (
    fibonacci_multipliers,
    has_global_coverage,
    haversine_distance_m,
)
from backend.apps.meals.recommendation.queries import Candidate
from backend.apps.meals.recommendation.scoring import score_candidate
from backend.apps.meals.recommendation.service import (
    _build_agent_candidate_selection,
    _sample_recommendation_from_agent_pool,
)
from backend.apps.venues.models import MenuItemModel, VenueCategory, VenueModel


def _candidate(
    *,
    menu_item_id: int,
    score: float,
) -> Candidate:
    venue = VenueModel(
        id=menu_item_id,
        yelp_id=f"venue-{menu_item_id}",
        name=f"Venue {menu_item_id}",
        category=VenueCategory.RESTAURANT,
        latitude=37.7749,
        longitude=-122.4194,
    )
    menu_item = MenuItemModel(
        id=menu_item_id,
        venue_id=menu_item_id,
        position=0,
        name=f"Item {menu_item_id}",
        calories=600,
        protein_g=Decimal("40.0"),
        carbs_g=Decimal("50.0"),
        fat_g=Decimal("20.0"),
    )
    return Candidate(
        menu_item=menu_item,
        venue=venue,
        distance_m=250.0,
        score=score,
    )


class _DeterministicRng:
    def __init__(self, values: list[float]) -> None:
        self._values = values
        self._index = 0

    def uniform(self, a: float, b: float) -> float:
        value = self._values[self._index % len(self._values)]
        self._index += 1
        return a + (b - a) * value


def test_haversine_distance_basic_sanity() -> None:
    distance = haversine_distance_m(
        latitude_1=37.7749,
        longitude_1=-122.4194,
        latitude_2=37.7759,
        longitude_2=-122.4194,
    )

    # Roughly 111 meters for 0.001 latitude difference.
    assert 100 <= distance <= 125


def test_fibonacci_multipliers_progression() -> None:
    sequence = fibonacci_multipliers()
    first_values = [next(sequence) for _ in range(6)]
    assert first_values == [1, 2, 3, 5, 8, 13]


def test_global_coverage_detection_eventually_true() -> None:
    assert has_global_coverage(latitude=37.7749, radius_m=50_000_000)


def test_scoring_prefers_higher_protein_density() -> None:
    high_protein_score = score_candidate(
        calories=600,
        protein_g=Decimal("45.0"),
        fat_g=Decimal("18.0"),
        distance_m=400,
        meal_type="lunch",
    )
    low_protein_score = score_candidate(
        calories=600,
        protein_g=Decimal("20.0"),
        fat_g=Decimal("18.0"),
        distance_m=200,
        meal_type="lunch",
    )

    assert high_protein_score > low_protein_score


def test_agent_candidate_selection_keeps_ids_and_limit() -> None:
    ranked = [
        _candidate(menu_item_id=1, score=120.0),
        _candidate(menu_item_id=2, score=119.5),
        _candidate(menu_item_id=3, score=118.9),
        _candidate(menu_item_id=4, score=118.2),
        _candidate(menu_item_id=5, score=104.0),
    ]
    selection = _build_agent_candidate_selection(
        ranked_candidates=ranked,
        limit_candidates=4,
        rng=_DeterministicRng([0.95, 0.7, 0.6, 0.5, 0.4]),
    )

    selected_ids = [
        candidate.menu_item.id for candidate in selection.ordered_candidates
    ]
    assert len(selected_ids) == 4
    assert set(selected_ids) == {1, 2, 3, 4}
    assert set(selection.adjusted_scores) == {1, 2, 3, 4}
    assert selection.diversified_ids == {1, 2, 3, 4}


def test_agent_candidate_selection_applies_diversity_adjustments() -> None:
    ranked = [
        _candidate(menu_item_id=1, score=120.0),
        _candidate(menu_item_id=2, score=119.8),
        _candidate(menu_item_id=3, score=119.4),
        _candidate(menu_item_id=4, score=119.0),
    ]
    selection = _build_agent_candidate_selection(
        ranked_candidates=ranked,
        limit_candidates=4,
        rng=_DeterministicRng([0.92, 0.65, 0.35, 0.15, 1.0]),
    )

    base_scores = {
        candidate.menu_item.id: round(candidate.score, 4) for candidate in ranked
    }
    assert any(
        selection.adjusted_scores[candidate_id] != base_scores[candidate_id]
        for candidate_id in selection.diversified_ids
    )


def test_agent_candidate_selection_can_reorder_top_candidate() -> None:
    ranked = [
        _candidate(menu_item_id=1, score=120.0),
        _candidate(menu_item_id=2, score=119.9),
        _candidate(menu_item_id=3, score=119.8),
        _candidate(menu_item_id=4, score=119.7),
    ]
    selection = _build_agent_candidate_selection(
        ranked_candidates=ranked,
        limit_candidates=4,
        rng=_DeterministicRng([0.99, 0.99, 0.99, 0.99, 0.5]),
    )

    assert selection.ordered_candidates[0].menu_item.id != 1


def test_agent_candidate_selection_limits_top_pool_input_size() -> None:
    ranked = [
        _candidate(menu_item_id=1, score=120.0),
        _candidate(menu_item_id=2, score=119.9),
        _candidate(menu_item_id=3, score=119.8),
        _candidate(menu_item_id=4, score=119.7),
        _candidate(menu_item_id=5, score=119.6),
        _candidate(menu_item_id=6, score=119.5),
        _candidate(menu_item_id=7, score=119.4),
        _candidate(menu_item_id=8, score=119.3),
    ]
    selection = _build_agent_candidate_selection(
        ranked_candidates=ranked,
        limit_candidates=8,
        rng=_DeterministicRng([0.95, 0.85, 0.75, 0.65, 0.55, 0.45, 0.35, 0.25]),
    )

    assert len(selection.diversified_ids) == 5
    assert len(selection.ordered_candidates) == 5


def test_sample_recommendation_from_agent_pool_can_pick_alternative() -> None:
    by_id = {
        1: _candidate(menu_item_id=1, score=120.0),
        2: _candidate(menu_item_id=2, score=118.0),
        3: _candidate(menu_item_id=3, score=117.0),
    }

    sampled_id = _sample_recommendation_from_agent_pool(
        recommended_id=1,
        alternative_ids=[2, 3],
        by_id=by_id,
        rng=_DeterministicRng([0.99, 0.9, 0.8, 0.7]),
    )

    assert sampled_id in {1, 2, 3}
    assert sampled_id != 1
