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
    data = payload.model_dump(mode="json")
    if data.get("warnings") is None:
        data["warnings"] = []
    if data.get("errors") is None:
        data["errors"] = []
    if data.get("sources") is None:
        data["sources"] = []
    if not data.get("serving_basis"):
        data["serving_basis"] = "per_item"
    return data
