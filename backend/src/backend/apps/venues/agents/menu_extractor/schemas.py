from typing import Self

from pydantic import BaseModel, Field, field_validator, model_validator


class EmptyMenuItemNameError(ValueError):
    def __init__(self) -> None:
        super().__init__("name must not be empty")


class MenuItem(BaseModel):
    position: int = Field(ge=0)
    name: str
    description: str | None = None
    image_url: str | None = None
    price: float | None = Field(default=None, ge=0)
    calories: int | None = Field(default=None, ge=0)
    protein_g: float | None = Field(default=None, ge=0)
    carbs_g: float | None = Field(default=None, ge=0)
    fat_g: float | None = Field(default=None, ge=0)
    categories: list[str] | None = None

    @field_validator("name")
    @classmethod
    def _strip_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise EmptyMenuItemNameError
        return cleaned

    @field_validator("description")
    @classmethod
    def _strip_description(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class Menu(BaseModel):
    items: list[MenuItem]
    warnings: list[str] | None = None
    confidence: float | None = None

    def normalize_positions(self) -> Self:
        for index, item in enumerate(self.items):
            item.position = index
        return self

    @model_validator(mode="after")
    def _set_confidence(self) -> Self:
        if self.confidence is not None:
            return self

        items_count = len(self.items)
        if items_count == 0:
            self.confidence = 0.0
            return self

        items_with_price = sum(1 for item in self.items if item.price is not None)
        items_with_description = sum(1 for item in self.items if item.description)
        items_with_categories = sum(1 for item in self.items if item.categories)
        items_with_macros = sum(
            1
            for item in self.items
            if item.calories is not None
            and item.protein_g is not None
            and item.carbs_g is not None
            and item.fat_g is not None
        )

        item_count_signal = min(1.0, items_count / 20.0)
        score = (
            0.35 * item_count_signal
            + 0.25 * (items_with_price / items_count)
            + 0.15 * (items_with_description / items_count)
            + 0.15 * (items_with_categories / items_count)
            + 0.10 * (items_with_macros / items_count)
        )

        short_name_items = sum(1 for item in self.items if len(item.name) <= 2)
        if short_name_items == items_count:
            score = min(score, 0.3)

        self.confidence = max(0.0, min(score, 1.0))
        return self
