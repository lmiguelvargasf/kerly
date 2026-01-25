from pydantic import BaseModel, Field, field_validator


class ExtractedMenuItem(BaseModel):
    position: int = Field(ge=0)
    name: str
    description: str | None = None
    image_url: str | None = None
    price: str | None = None
    calories: int | None = None
    protein_g: float | None = None
    carbs_g: float | None = None
    fat_g: float | None = None
    categories: list[str] | None = None

    @field_validator("name")
    @classmethod
    def _strip_name(cls, value: str) -> str:
        return value.strip()


class ExtractedMenu(BaseModel):
    items: list[ExtractedMenuItem]
    warnings: list[str] | None = None
    confidence: float | None = None
