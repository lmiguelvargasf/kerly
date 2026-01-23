import asyncio
import json
from enum import StrEnum

from google import genai
from google.genai import errors as genai_errors
from google.genai import types
from loguru import logger

from backend.apps.meals.schemas import MacroEnrichmentResolvedPayload
from backend.config.base import settings


class GeminiMacroModel(StrEnum):
    gemini_3_flash_preview = "gemini-3-flash-preview"
    gemini_2_5_flash = "gemini-2.5-flash"


GEMINI_MACRO_MODELS = [model.value for model in GeminiMacroModel]


def _is_rate_limit_error(exc: Exception) -> bool:
    status_code = getattr(exc, "status_code", None)
    if status_code == 429:
        return True
    return "RESOURCE_EXHAUSTED" in str(exc) or "429" in str(exc)


def _build_prompt(
    *,
    venue_snapshot: dict[str, object | None],
    item_snapshot: dict[str, object | None],
) -> str:
    return (
        "Estimate nutrition macros for the menu item using only grounded facts. "
        "Return strict JSON that matches the schema. "
        "If you cannot justify a number, return null for that field. "
        "Provide sources as a list of strings. "
        "Include warnings and errors as lists of strings. "
        "Set serving_basis to 'per_item'.\n\n"
        f"Venue: {json.dumps(venue_snapshot, ensure_ascii=False)}\n"
        f"Item: {json.dumps(item_snapshot, ensure_ascii=False)}"
    )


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


async def resolve_macro_payload(
    *,
    venue_snapshot: dict[str, object | None],
    item_snapshot: dict[str, object | None],
    client: genai.Client | None = None,
) -> tuple[MacroEnrichmentResolvedPayload, str]:
    active_client = client or genai.Client(api_key=settings.gemini_api_key)
    prompt = _build_prompt(
        venue_snapshot=venue_snapshot,
        item_snapshot=item_snapshot,
    )

    for index, model in enumerate(GEMINI_MACRO_MODELS):
        logger.info("Resolving macros with model {}", model)
        try:
            config = types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=MacroEnrichmentResolvedPayload,
            )
            response = await asyncio.to_thread(
                active_client.models.generate_content,
                model=model,
                contents=[prompt],
                config=config,
            )
            parsed = response.parsed
            if isinstance(parsed, MacroEnrichmentResolvedPayload):
                return parsed, model
            return MacroEnrichmentResolvedPayload.model_validate(parsed), model
        except genai_errors.ClientError as exc:
            if _is_rate_limit_error(exc):
                if index < len(GEMINI_MACRO_MODELS) - 1:
                    logger.warning(
                        "Macro resolve rate limited on {}; trying next model",
                        model,
                    )
                    continue
                raise
            raise

    raise RuntimeError("resolve_error:unknown")
