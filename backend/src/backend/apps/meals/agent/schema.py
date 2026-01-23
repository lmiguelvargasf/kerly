from pydantic import BaseModel, Field


class MacroEnrichmentResolvedPayload(BaseModel):
    calories: float | None
    protein_g: float | None
    carbs_g: float | None
    fat_g: float | None
    confidence: float
    warnings: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
    sources: list[str] = Field(default_factory=list)
    serving_basis: str = "per_item"


def normalize_macro_payload(
    payload: MacroEnrichmentResolvedPayload,
) -> dict[str, object]:
    return payload.model_dump(mode="json")
