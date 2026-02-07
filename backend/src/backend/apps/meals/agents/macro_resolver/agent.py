import json
import re
import time
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal, TypedDict

from google import genai
from google.genai.interactions import GenerationConfigParam, ThinkingLevel
from loguru import logger
from pydantic import ValidationError

from backend.ai.abstract_agent import AbstractAgent
from backend.ai.agent_config import AgentConfig
from backend.config.base import settings

from .messages import (
    EMPTY_PAYLOAD_ERROR,
    EMPTY_PAYLOAD_WARNING,
    INVALID_JSON_MESSAGE,
    NO_TEXT_OUTPUT_MESSAGE,
    RETRY_MESSAGE,
)
from .schemas import MenuItemMacros


@dataclass(frozen=True, slots=True)
class MacroResolverInput:
    item_name: str
    item_description: str
    venue_name: str | None = None
    venue_address: str | None = None


@dataclass(frozen=True, slots=True)
class MacroResolverConfig(AgentConfig):
    """Configuration for macro estimation."""

    temperature: float = 0.1
    top_p: float = 0.9
    thinking_level: ThinkingLevel = "low"
    max_output_tokens: int = 512
    max_attempts: int = 4


class _GoogleSearchTool(TypedDict):
    type: Literal["google_search"]


class MacroResolverAgent(
    AbstractAgent[MacroResolverInput, MenuItemMacros, MacroResolverConfig]
):
    """Agent that estimates menu-item macros using grounded search."""

    def __init__(
        self,
        config: MacroResolverConfig | None = None,
        client: genai.Client | None = None,
        system_prompt: str | None = None,
        tools: list[_GoogleSearchTool] | None = None,
    ) -> None:
        super().__init__(system_prompt=system_prompt)
        self.config = config or MacroResolverConfig()
        self.client = client or genai.Client(api_key=settings.gemini_api_key)
        if tools is None:
            self.tools: list[_GoogleSearchTool] = [{"type": "google_search"}]
        else:
            self.tools = tools

    def _build_initial_input(self, input_data: MacroResolverInput) -> str:
        """Format user-visible input for the system prompt."""
        query_1 = self._build_primary_macro_query(
            item_name=input_data.item_name,
            item_description=input_data.item_description,
        )
        query_2 = self._build_venue_query(
            item_name=input_data.item_name,
            venue_name=input_data.venue_name,
            venue_address=input_data.venue_address,
        )
        lines = [
            f"item_name: {input_data.item_name}",
            f"item_description: {input_data.item_description}",
            f"search_query_1: {query_1}",
        ]
        if input_data.venue_name:
            lines.append(f"venue_name: {input_data.venue_name}")
        if input_data.venue_address:
            lines.append(f"venue_address: {input_data.venue_address}")
        if query_2:
            lines.append(f"search_query_2: {query_2}")
        return "\n".join(lines)

    def _build_primary_macro_query(
        self,
        *,
        item_name: str,
        item_description: str,
    ) -> str:
        keywords = self._description_keywords(item_description)
        return " ".join(
            ["calories protein carbs fat", item_name.strip(), keywords]
        ).strip()

    def _build_venue_query(
        self,
        *,
        item_name: str,
        venue_name: str | None,
        venue_address: str | None,
    ) -> str | None:
        if not venue_name or not venue_address:
            return None
        return " ".join(
            [venue_name.strip(), venue_address.strip(), item_name.strip(), "nutrition"]
        ).strip()

    def _description_keywords(self, text: str, *, limit: int = 10) -> str:
        words = re.findall(r"[A-Za-z0-9]+", text.lower())
        filtered = [word for word in words if len(word) > 2]
        return " ".join(filtered[:limit])

    async def resolve(self, input_data: MacroResolverInput) -> MenuItemMacros:
        """Resolve menu-item macros with retries."""
        initial_input = self._build_initial_input(input_data)
        self.initial_input = initial_input
        current_input = initial_input
        previous_interaction_id = None

        for attempt in range(1, self.config.max_attempts + 1):
            llm_start_ns = time.perf_counter_ns()
            logger.info("Current input: {}", current_input)
            if previous_interaction_id is None:
                response = self.client.interactions.create(
                    model=self.config.model,
                    input=current_input,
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
            else:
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
        outputs: Sequence[object] | None,
    ) -> str | None:
        if outputs is None:
            return None
        for output in outputs:
            if getattr(output, "type", None) != "text":
                continue
            text = getattr(output, "text", None)
            if isinstance(text, str):
                return text
        return None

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
            calories=0,
            protein_g=0.0,
            carbs_g=0.0,
            fat_g=0.0,
            confidence=0.0,
            thought_process=(
                "No reliable macro estimate was produced after max attempts."
            ),
            warnings=[EMPTY_PAYLOAD_WARNING],
            errors=[EMPTY_PAYLOAD_ERROR],
            sources=[],
            serving_basis="per_item",
        )
