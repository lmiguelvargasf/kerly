from typing import Annotated, Literal

from msgspec import Meta, Struct


class MealRecommendationRequest(Struct):
    latitude: Annotated[float, Meta(ge=-90, le=90)]
    longitude: Annotated[float, Meta(ge=-180, le=180)]
    meal_type: Literal["lunch", "dinner"] | None = None
    limit_candidates: Annotated[int, Meta(ge=1, le=500)] = 200
    user_context: Annotated[str, Meta(min_length=1, max_length=1_000)] | None = None


class RecommendationVenue(Struct):
    id: int
    name: str
    latitude: float
    longitude: float
    address1: str | None = None
    address2: str | None = None
    address3: str | None = None
    city: str | None = None
    state: str | None = None
    zip_code: str | None = None
    country: str | None = None


class RecommendationItem(Struct):
    menu_item_id: int
    name: str
    description: str | None
    price: str | None
    calories: int
    protein_g: float
    carbs_g: float
    fat_g: float
    distance_m: float
    score: float
    venue: RecommendationVenue


class MealRecommendationResponse(Struct):
    recommended: RecommendationItem
    alternatives: list[RecommendationItem]
    explanation: str
    warnings: list[str] | None = None
