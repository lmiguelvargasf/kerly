import asyncio

from google import genai
from google.genai import errors as genai_errors
from google.genai import types
from loguru import logger

from backend.apps.meals.agent.client import GEMINI_MACRO_MODELS, is_rate_limit_error
from backend.apps.meals.agent.prompt import build_prompt
from backend.apps.meals.agent.schema import MacroEnrichmentResolvedPayload
from backend.config.base import settings


async def resolve_macro_payload(
    *,
    venue_snapshot: dict[str, object | None],
    item_snapshot: dict[str, object | None],
    client: genai.Client | None = None,
) -> tuple[MacroEnrichmentResolvedPayload, str]:
    active_client = client or genai.Client(api_key=settings.gemini_api_key)
    prompt = build_prompt(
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
            if is_rate_limit_error(exc):
                if index < len(GEMINI_MACRO_MODELS) - 1:
                    logger.warning(
                        "Macro resolve rate limited on {}; trying next model",
                        model,
                    )
                    continue
                raise
            raise

    raise RuntimeError("resolve_error:all_models_exhausted")
