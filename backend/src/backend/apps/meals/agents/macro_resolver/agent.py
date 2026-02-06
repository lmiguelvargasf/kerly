import json
import time
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

from google import genai
from google.genai import errors as genai_errors
from google.genai.interactions import GenerationConfigParam, ThinkingLevel
from loguru import logger
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from backend.ai import GEMINI_MODELS, is_rate_limit_error
from backend.ai.abstract_agent import AbstractAgent
from backend.ai.agent_config import AgentConfig
from backend.apps.llmops.decorators import trace_run
from backend.config.base import settings

from .messages import (
    EMPTY_PAYLOAD_ERROR,
    EMPTY_PAYLOAD_WARNING,
    INVALID_JSON_MESSAGE,
    NO_TEXT_OUTPUT_MESSAGE,
    RETRY_MESSAGE,
)
from .schemas import MenuItemMacros

AGENT_NAME = "nutrition-macro-estimator"
AGENT_VERSION = 2
_MISSING_ITEM_NAME = "Unknown menu item"
_MISSING_ITEM_DESCRIPTION = "No description provided."


@dataclass(frozen=True, slots=True)
class MacroResolverInput:
    item_name: str
    item_description: str
    venue_name: str | None = None
    venue_address: str | None = None
    menu_url: str | None = None
    price: str | None = None


@dataclass(frozen=True, slots=True)
class MacroResolverConfig(AgentConfig):
    """Configuration for macro estimation."""

    temperature: float = 0.1
    top_p: float = 0.9
    thinking_level: ThinkingLevel = "low"
    max_output_tokens: int = 512
    max_attempts: int = 4


class _ResponseOutput(Protocol):
    type: str
    text: str


class MacroResolverAgent(
    AbstractAgent[MacroResolverInput, MenuItemMacros, MacroResolverConfig]
):
    """Agent that estimates menu-item macros using grounded search."""

    def __init__(
        self,
        config: MacroResolverConfig | None = None,
        client: genai.Client | None = None,
        system_prompt: str | None = None,
        tools: list[dict[str, str]] | None = None,
    ) -> None:
        super().__init__(system_prompt=system_prompt)
        self.config = config or MacroResolverConfig()
        self.client = client or genai.Client(api_key=settings.gemini_api_key)
        self.tools = tools or [{"type": "google_search"}]

    def _build_initial_input(self, input_data: MacroResolverInput) -> str:
        """Format user-visible input for the system prompt."""
        lines = [
            f"item_name: {input_data.item_name}",
            f"item_description: {input_data.item_description}",
        ]
        if input_data.venue_name:
            lines.append(f"venue_name: {input_data.venue_name}")
        if input_data.venue_address:
            lines.append(f"venue_address: {input_data.venue_address}")
        if input_data.menu_url:
            lines.append(f"menu_url: {input_data.menu_url}")
        if input_data.price:
            lines.append(f"price: {input_data.price}")
        return "\n".join(lines)

    async def resolve(self, input_data: MacroResolverInput) -> MenuItemMacros:
        """Resolve menu-item macros with retries."""
        initial_input = self._build_initial_input(input_data)
        self.initial_input = initial_input
        current_input = initial_input
        previous_interaction_id = None

        for attempt in range(1, self.config.max_attempts + 1):
            llm_start_ns = time.perf_counter_ns()
            logger.info("Current input: {}", current_input)
            response = self.client.interactions.create(
                model=self.config.model,
                input=current_input,
                previous_interaction_id=previous_interaction_id,
                tools=self.tools,
                system_instruction=self.system_prompt,
                response_format=MenuItemMacros.model_json_schema(),
                generation_config=GenerationConfigParam(
                    temperature=self.config.temperature,
                    top_p=self.config.top_p,
                    max_output_tokens=self.config.max_output_tokens,
                    thinking_summaries=self.config.thinking_summaries,
                    thinking_level=self.config.thinking_level,
                ),
            )
            timing = self._record_interaction(response, llm_start_ns)
            logger.info("LLM call time: {:.2f}s", timing.duration_seconds)
            if response.id:
                previous_interaction_id = response.id

            response_text = self._extract_text_output(response.outputs)
            if response_text is None:
                logger.warning(
                    "No text output received from LLM on attempt {}.", attempt
                )
                current_input = (
                    f"{initial_input}\n\n{NO_TEXT_OUTPUT_MESSAGE}\n{RETRY_MESSAGE}"
                )
                continue

            macros = self._parse_macros(response_text)
            if macros is None:
                current_input = (
                    f"{initial_input}\n\n{INVALID_JSON_MESSAGE}\n{RETRY_MESSAGE}"
                )
                continue

            logger.info("Resolved macros on attempt {}", attempt)
            return macros

        logger.warning(
            "No valid macros resolved after {} attempts.",
            self.config.max_attempts,
        )
        return self._empty_macros()

    def _extract_text_output(
        self,
        outputs: Sequence[_ResponseOutput] | None,
    ) -> str | None:
        if outputs is None:
            return None
        text_output = next(
            (output for output in outputs if output.type == "text"), None
        )
        if text_output is None:
            return None
        return text_output.text

    def _parse_macros(self, raw_text: str) -> MenuItemMacros | None:
        try:
            return MenuItemMacros.model_validate_json(raw_text)
        except ValidationError as exc:
            macros = self._fallback_parse_macros(raw_text)
            if macros is None:
                logger.warning("JSON parsing error: {}", exc)
            return macros

    def _fallback_parse_macros(self, raw_text: str) -> MenuItemMacros | None:
        text = self._strip_fenced_json(raw_text.strip())
        if text.startswith("{{") and text.endswith("}}"):
            text = text[1:-1].strip()

        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            return None

        if not isinstance(data, dict):
            return None

        data.setdefault("warnings", [])
        data.setdefault("errors", [])
        data.setdefault("sources", [])
        data.setdefault("serving_basis", "per_item")

        try:
            return MenuItemMacros.model_validate(data)
        except ValidationError:
            return None

    def _strip_fenced_json(self, text: str) -> str:
        if not text.startswith("```"):
            return text

        stripped = text.strip()
        if stripped.startswith("```json"):
            stripped = stripped.removeprefix("```json").strip()
        elif stripped.startswith("```"):
            stripped = stripped.removeprefix("```").strip()
        if stripped.endswith("```"):
            stripped = stripped.removesuffix("```").strip()
        return stripped

    def _empty_macros(self) -> MenuItemMacros:
        return MenuItemMacros(
            confidence=0.0,
            warnings=[EMPTY_PAYLOAD_WARNING],
            errors=[EMPTY_PAYLOAD_ERROR],
            sources=[],
            serving_basis="per_item",
        )


def _snapshot_string(value: object | None) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _snapshot_to_input(
    *,
    venue_snapshot: dict[str, object | None],
    item_snapshot: dict[str, object | None],
) -> MacroResolverInput:
    return MacroResolverInput(
        item_name=_snapshot_string(item_snapshot.get("name")) or _MISSING_ITEM_NAME,
        item_description=(
            _snapshot_string(item_snapshot.get("description"))
            or _MISSING_ITEM_DESCRIPTION
        ),
        venue_name=_snapshot_string(venue_snapshot.get("name")),
        venue_address=_snapshot_string(venue_snapshot.get("address")),
        menu_url=_snapshot_string(venue_snapshot.get("menu_url")),
        price=_snapshot_string(item_snapshot.get("price")),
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
) -> tuple[MenuItemMacros, str]:
    del session, job_id, attempt

    active_client = client or genai.Client(api_key=settings.gemini_api_key)
    agent_input = _snapshot_to_input(
        venue_snapshot=venue_snapshot,
        item_snapshot=item_snapshot,
    )

    for index, model in enumerate(GEMINI_MODELS):
        logger.info("Resolving macros with model {}", model)
        try:
            agent = MacroResolverAgent(
                config=MacroResolverConfig(model=model),
                client=active_client,
            )
            return await agent.resolve(agent_input), model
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
