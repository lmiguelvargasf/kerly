import asyncio
import json

from google import genai
from google.genai import errors as genai_errors
from google.genai import types
from loguru import logger
from sqlalchemy.ext.asyncio import AsyncSession

from backend.ai import GEMINI_MODELS, is_rate_limit_error
from backend.apps.llmops.decorators import trace_run
from backend.apps.meals.agent.constants import AGENT_NAME, AGENT_VERSION
from backend.apps.meals.agent.schema import MacroEnrichmentResolvedPayload
from backend.config.base import settings


def _build_prompt(
    venue_snapshot: dict[str, object | None],
    item_snapshot: dict[str, object | None],
) -> str:
    venue_json = json.dumps(venue_snapshot, ensure_ascii=False)
    item_json = json.dumps(item_snapshot, ensure_ascii=False)
    return (
        "You are a nutrition analyst. Estimate calories and macros for the menu item.\n"
        "Return ONLY a JSON object matching "
        "MacroEnrichmentResolvedPayload "
        "with fields: calories, protein_g, carbs_g, fat_g, confidence, "
        "warnings, errors, sources, serving_basis.\n"
        "Use null for unknown numeric values. Confidence must be between 0 and 1.\n"
        f"Venue JSON: {venue_json}\n"
        f"Item JSON: {item_json}"
    )


@trace_run(
    agent_name=AGENT_NAME,
    agent_version=AGENT_VERSION,
    stage="resolve",
    job_type="macro_enrichment_job",
)
async def resolve_macro_payload(
    *,
    venue_snapshot: dict[str, object | None],
    item_snapshot: dict[str, object | None],
    client: genai.Client | None = None,
    session: AsyncSession | None = None,
    job_id: int | None = None,
    attempt: int = 1,
) -> tuple[MacroEnrichmentResolvedPayload, str]:
    active_client = client or genai.Client(api_key=settings.gemini_api_key)

    prompt_text = _build_prompt(venue_snapshot, item_snapshot)

    for index, model in enumerate(GEMINI_MODELS):
        logger.info("Resolving macros with model {}", model)
        try:
            grounding_tool = types.Tool(google_search=types.GoogleSearch())
            config = types.GenerateContentConfig(
                response_schema=MacroEnrichmentResolvedPayload,
                tools=[grounding_tool],
                temperature=0.2,
            )
            response = await asyncio.to_thread(
                active_client.models.generate_content,
                model=model,
                contents=[prompt_text],
                config=config,
            )
            parsed = response.parsed
            if parsed is None:
                text = response.text
                if not text:
                    raise RuntimeError("resolve_error:empty_response")
                if text.startswith("```"):
                    text = text.strip()
                    text = text.removeprefix("```json").removeprefix("```")
                    text = text.removesuffix("```").strip()
                text = text.strip()
                if text.startswith("{{") and text.endswith(
                    "}}"
                ):  # model returned double braces
                    text = text[1:-1].strip()
                try:
                    parsed = json.loads(text)
                except json.JSONDecodeError as exc:
                    raise RuntimeError("resolve_error:invalid_json") from exc
            if isinstance(parsed, MacroEnrichmentResolvedPayload):
                return parsed, model
            return MacroEnrichmentResolvedPayload.model_validate(parsed), model
        except genai_errors.ClientError as exc:
            if is_rate_limit_error(exc):
                if index < len(GEMINI_MODELS) - 1:
                    logger.warning(
                        "Macro resolve rate limited on {}; trying next model",
                        model,
                    )
                    continue
                raise
            raise

    raise RuntimeError("resolve_error:all_models_exhausted")
