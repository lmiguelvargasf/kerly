from typing import Final, Literal

DEFAULT_RADIUS_M: Final[int] = 2_000
MIN_REQUIRED_CANDIDATES: Final[int] = 4
MAX_ALTERNATIVES: Final[int] = 3

DIVERSITY_POOL_SIZE: Final[int] = 12
DIVERSITY_MIN_POOL_SIZE: Final[int] = 4
DIVERSITY_SCORE_BAND: Final[float] = 10.0
DIVERSITY_SAMPLING_TEMPERATURE: Final[float] = 3.0
DIVERSITY_SCORE_JITTER: Final[float] = 2.0

BASE_SCORE: Final[float] = 100.0
W_PROTEIN: Final[float] = 80.0
W_DISTANCE: Final[float] = 18.0
W_CAL_EXTREME: Final[float] = 20.0
W_FAT: Final[float] = 8.0

MealType = Literal["lunch", "dinner"]
DEFAULT_MEAL_TYPE: Final[MealType] = "lunch"
MEAL_CALORIE_BANDS: Final[dict[MealType, tuple[int, int]]] = {
    "lunch": (450, 900),
    "dinner": (550, 1100),
}
