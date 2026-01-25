import asyncio
import json

from google import genai
from google.genai import errors as genai_errors
from google.genai import types
from loguru import logger
from sqlalchemy.ext.asyncio import AsyncSession

from backend.apps.llmops.decorators import trace_run
from backend.apps.llmops.models import PromptModel
from backend.apps.meals.agent.client import GEMINI_MACRO_MODELS, is_rate_limit_error
from backend.apps.meals.agent.constants import AGENT_NAME, AGENT_VERSION
from backend.apps.meals.agent.schema import MacroEnrichmentResolvedPayload
from backend.apps.venues.session import session_from
from backend.config.base import settings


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
    prompt: PromptModel | None = None,
) -> tuple[MacroEnrichmentResolvedPayload, str]:
    active_client = client or genai.Client(api_key=settings.gemini_api_key)

    if prompt is None:
        async with session_from(session) as db_session:
            from backend.apps.llmops.services import get_prompt

            prompt = await get_prompt(
                db_session,
                agent_name=AGENT_NAME,
                version=AGENT_VERSION,
            )

    prompt_text = prompt.content.replace(
        "{venue_json}",
        json.dumps(venue_snapshot, ensure_ascii=False),
    ).replace(
        "{item_json}",
        json.dumps(item_snapshot, ensure_ascii=False),
    )

    for index, model in enumerate(GEMINI_MACRO_MODELS):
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
                if index < len(GEMINI_MACRO_MODELS) - 1:
                    logger.warning(
                        "Macro resolve rate limited on {}; trying next model",
                        model,
                    )
                    continue
                raise
            raise

    raise RuntimeError("resolve_error:all_models_exhausted")
