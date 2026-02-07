import json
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

from .messages import (
    INVALID_JSON_MESSAGE,
    NO_TEXT_OUTPUT_MESSAGE,
    RETRY_FEW_ITEMS_MESSAGE,
)
from .schemas import Menu


@dataclass(frozen=True, slots=True)
class MenuExtractionInput:
    menu_url: str


@dataclass(frozen=True, slots=True)
class MenuExtractorConfig(AgentConfig):
    """Configuration for the MenuExtractorAgent."""

    temperature: float = 0.2
    top_p: float = 0.9
    thinking_level: ThinkingLevel = "low"
    max_attempts: int = 5


class _UrlContextTool(TypedDict):
    type: Literal["url_context"]


class MenuExtractorAgent(AbstractAgent[MenuExtractionInput, Menu, MenuExtractorConfig]):
    """Agent for extracting menu items from a menu URL."""

    def __init__(
        self,
        config: MenuExtractorConfig | None = None,
        client: genai.Client | None = None,
        system_prompt: str | None = None,
        tools: list[_UrlContextTool] | None = None,
    ) -> None:
        super().__init__(system_prompt=system_prompt)
        self.config = config or MenuExtractorConfig()
        self.client = client or genai.Client()
        if tools is None:
            self.tools: list[_UrlContextTool] = [{"type": "url_context"}]
        else:
            self.tools = tools

    def _build_initial_input(self, menu_url: str) -> str:
        """Format the URL input expected by the prompt."""
        return f"menu_url: {menu_url}"

    async def resolve(self, input_data: MenuExtractionInput) -> Menu:
        """Run extraction with retries and return a normalized Menu result."""
        initial_input = self._build_initial_input(input_data.menu_url)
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
                    response_format=Menu.model_json_schema(),
                    generation_config=GenerationConfigParam(
                        temperature=self.config.temperature,
                        top_p=self.config.top_p,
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
                    response_format=Menu.model_json_schema(),
                    generation_config=GenerationConfigParam(
                        temperature=self.config.temperature,
                        top_p=self.config.top_p,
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
                current_input = f"{initial_input}\n\n{NO_TEXT_OUTPUT_MESSAGE}"
                continue

            menu = self._parse_menu(response_text)
            if menu is None:
                current_input = f"{initial_input}\n\n{INVALID_JSON_MESSAGE}"
                continue

            menu = self._normalize_menu(menu)
            logger.info("Extracted {} menu items", len(menu.items))

            if len(menu.items) <= 1 and attempt < self.config.max_attempts:
                current_input = f"{initial_input}\n\n{RETRY_FEW_ITEMS_MESSAGE}"
                continue

            return menu

        logger.warning(
            "No valid menu extracted after {} attempts.", self.config.max_attempts
        )
        return self._empty_menu()

    def _extract_text_output(
        self,
        outputs: Sequence[object] | None,
    ) -> str | None:
        """Pick the first text output from the LLM response payload."""
        if outputs is None:
            return None
        for output in outputs:
            if getattr(output, "type", None) != "text":
                continue
            text = getattr(output, "text", None)
            if isinstance(text, str):
                return text
        return None

    def _parse_menu(self, raw_text: str) -> Menu | None:
        """Parse and validate the menu JSON, falling back to manual parsing."""
        try:
            return Menu.model_validate_json(raw_text)
        except ValidationError as exc:
            menu = self._fallback_parse_menu(raw_text)
            if menu is None:
                logger.warning("JSON parsing error: {}", exc)
            return menu

    def _fallback_parse_menu(self, raw_text: str) -> Menu | None:
        """Best-effort JSON parsing when strict validation fails."""
        try:
            data = json.loads(raw_text)
        except json.JSONDecodeError:
            return None

        if isinstance(data, list):
            data = {"items": data}

        if not isinstance(data, dict):
            return None

        if "items" not in data:
            return None

        data.setdefault("warnings", None)
        data.setdefault("confidence", None)

        try:
            return Menu.model_validate(data)
        except ValidationError:
            return None

    def _normalize_menu(self, menu: Menu) -> Menu:
        """Ensure warning flags align with extracted items."""
        warnings = list(menu.warnings or [])
        if menu.items:
            if "no_items_extracted" in warnings:
                warnings.remove("no_items_extracted")
        else:
            if "no_items_extracted" not in warnings:
                warnings.append("no_items_extracted")
        return menu.model_copy(update={"warnings": warnings or None})

    def _empty_menu(self) -> Menu:
        """Return an empty menu payload with a warning and zero confidence."""
        return Menu(items=[], warnings=["no_items_extracted"], confidence=0.0)
