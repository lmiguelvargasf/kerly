from typing import Final, Literal

DEFAULT_RADIUS_M: Final[int] = 2_000
MIN_REQUIRED_CANDIDATES: Final[int] = 6
MAX_ALTERNATIVES: Final[int] = 5
MAX_ITEMS_PER_VENUE: Final[int] = 2

DIVERSITY_POOL_SIZE: Final[int] = 20
DIVERSITY_MIN_POOL_SIZE: Final[int] = 4
DIVERSITY_AGENT_POOL_INPUT_SIZE: Final[int] = 5
DIVERSITY_SCORE_BAND: Final[float] = 35.0
DIVERSITY_SAMPLING_TEMPERATURE: Final[float] = 3.0
DIVERSITY_SCORE_JITTER: Final[float] = 2.0
DIVERSITY_ORDER_BONUS: Final[float] = 14.0

FINAL_SELECTION_SCORE_BAND: Final[float] = 300.0
FINAL_SELECTION_TEMPERATURE: Final[float] = 200.0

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
