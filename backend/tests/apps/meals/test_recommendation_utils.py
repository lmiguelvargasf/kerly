from decimal import Decimal

from backend.apps.meals.recommendation.geo import (
    fibonacci_multipliers,
    has_global_coverage,
    haversine_distance_m,
)
from backend.apps.meals.recommendation.scoring import score_candidate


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
