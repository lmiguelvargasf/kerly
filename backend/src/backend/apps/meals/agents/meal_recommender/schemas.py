from typing import Literal

from pydantic import BaseModel, Field, field_validator


class MealRecommendationCandidate(BaseModel):
    menu_item_id: int
    name: str
    description: str | None = None
    price: float | None = Field(default=None, ge=0)
    calories: int = Field(ge=0)
    protein_g: float = Field(ge=0)
    carbs_g: float = Field(ge=0)
    fat_g: float = Field(ge=0)
    distance_m: float = Field(ge=0)
    score: float
    venue_name: str
    venue_address: str | None = None


class MealRecommendationInput(BaseModel):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    meal_type: Literal["lunch", "dinner"]
    user_context: str | None = Field(default=None, min_length=1, max_length=1_000)
    candidates: list[MealRecommendationCandidate]

    @field_validator("candidates")
    @classmethod
    def _require_candidates(
        cls, value: list[MealRecommendationCandidate]
    ) -> list[MealRecommendationCandidate]:
        if not value:
            raise ValueError
        return value

    @field_validator("user_context")
    @classmethod
    def _normalize_user_context(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError
        return cleaned


class MealRecommendationOutput(BaseModel):
    recommended_menu_item_id: int
    alternative_menu_item_ids: list[int] = Field(default_factory=list)
    explanation: str = Field(min_length=1)
    warnings: list[str] = Field(default_factory=list)

    @field_validator("alternative_menu_item_ids", mode="before")
    @classmethod
    def _normalize_alternatives(cls, value: object) -> list[int]:
        if value is None:
            return []
        if not isinstance(value, list):
            raise TypeError

        normalized: list[int] = []
        seen: set[int] = set()
        for item in value:
            if not isinstance(item, int):
                continue
            if item in seen:
                continue
            seen.add(item)
            normalized.append(item)
        return normalized[:5]

    @field_validator("warnings", mode="before")
    @classmethod
    def _normalize_warnings(cls, value: object) -> list[str]:
        if value is None:
            return []
        if not isinstance(value, list):
            raise TypeError

        normalized: list[str] = []
        for item in value:
            if not isinstance(item, str):
                continue
            cleaned = item.strip()
            if cleaned:
                normalized.append(cleaned)
        return normalized

    @field_validator("explanation")
    @classmethod
    def _normalize_explanation(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError
        return cleaned
