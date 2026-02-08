from decimal import Decimal

from .constants import (
    BASE_SCORE,
    DEFAULT_MEAL_TYPE,
    DEFAULT_RADIUS_M,
    MEAL_CALORIE_BANDS,
    W_CAL_EXTREME,
    W_DISTANCE,
    W_FAT,
    W_PROTEIN,
    MealType,
)


def _to_float(value: Decimal | float | int) -> float:
    return float(value)


def score_candidate(
    *,
    calories: int,
    protein_g: Decimal | float,
    fat_g: Decimal | float,
    distance_m: float,
    meal_type: MealType | None,
) -> float:
    normalized_type = meal_type or DEFAULT_MEAL_TYPE
    min_cal, max_cal = MEAL_CALORIE_BANDS[normalized_type]

    calorie_base = max(calories, 1)
    protein_density = (_to_float(protein_g) / calorie_base) * 100.0
    fat_density = (_to_float(fat_g) / calorie_base) * 100.0

    score = BASE_SCORE
    score -= W_DISTANCE * (distance_m / max(DEFAULT_RADIUS_M, 1))
    score += W_PROTEIN * protein_density
    score -= W_FAT * fat_density

    if calories < min_cal or calories > max_cal:
        score -= W_CAL_EXTREME

    return score
