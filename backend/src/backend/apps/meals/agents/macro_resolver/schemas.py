from pydantic import BaseModel, Field, field_validator


class MenuItemMacros(BaseModel):
    calories: float = Field(ge=0)
    protein_g: float = Field(ge=0)
    carbs_g: float = Field(ge=0)
    fat_g: float = Field(ge=0)
    confidence: float = Field(ge=0, le=1)
    thought_process: str = Field(min_length=1)
    warnings: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
    sources: list[str] = Field(default_factory=list)
    serving_basis: str = "per_item"

    @field_validator("warnings", "errors", "sources", mode="before")
    @classmethod
    def _normalize_string_lists(cls, value: object) -> list[str]:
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

    @field_validator("serving_basis")
    @classmethod
    def _normalize_serving_basis(cls, value: str) -> str:
        cleaned = value.strip().lower()
        return cleaned or "per_item"

    @field_validator("thought_process")
    @classmethod
    def _normalize_thought_process(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError
        return cleaned


def normalize_macro_payload(payload: MenuItemMacros) -> dict[str, object]:
    return payload.model_dump(mode="json")
