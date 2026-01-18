from typing import Literal

from msgspec import Struct


class Weight(Struct):
    value: float | None = None
    unit: Literal["kg", "lb"] | None = None


class Height(Struct):
    value_cm: float | None = None


class UserProfile(Struct):
    weight: Weight
    height: Height
    activity_level: Literal["sedentary", "light", "moderate", "high"]
    goal: Literal["lose", "maintain", "gain"]


class ParsedProfileResult(Struct):
    weight: Weight | None
    height: Height | None
    activity_level: Literal["sedentary", "light", "moderate", "high"] | None
    goal: Literal["lose", "maintain", "gain"] | None
    confidence: float
    missing_fields: list[Literal["weight", "height", "activity_level", "goal"]]
