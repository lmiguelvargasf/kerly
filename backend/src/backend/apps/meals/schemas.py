from pydantic import BaseModel


class MacroEnrichmentResolvedPayload(BaseModel):
    calories: float
    protein_g: float
    carbs_g: float
    fat_g: float
    confidence: float
    warnings: list[str]
    sources: list[str]
    serving_basis: str
