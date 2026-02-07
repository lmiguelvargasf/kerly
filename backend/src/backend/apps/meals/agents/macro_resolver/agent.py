import asyncio
import json
import re
import time
from dataclasses import dataclass

from google import genai
from google.genai import interactions
from google.genai.interactions import GenerationConfigParam, ThinkingLevel
from loguru import logger
from pydantic import ValidationError

from backend.ai.abstract_agent import AbstractAgent
from backend.ai.agent_config import AgentConfig
from backend.ai.constants import GeminiModel
from backend.ai.tool_types import GoogleSearchTool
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

    model: str = GeminiModel.GEMINI_3_FLASH_PREVIEW
    temperature: float = 0.1
    top_p: float = 0.8
    thinking_level: ThinkingLevel = "low"
    max_output_tokens: int = 512
    max_attempts: int = 4
    request_timeout_ms: int = 45_000
    retry_backoff_base_s: float = 1.0
    disable_search_on_timeout: bool = True


class MacroResolverAgent(
    AbstractAgent[MacroResolverInput, MenuItemMacros, MacroResolverConfig]
):
    """Agent that estimates menu-item macros using grounded search."""

    def __init__(
        self,
        config: MacroResolverConfig | None = None,
        client: genai.Client | None = None,
        system_prompt: str | None = None,
        tools: list[GoogleSearchTool] | None = None,
    ) -> None:
        super().__init__(system_prompt=system_prompt)
        self.config = config or MacroResolverConfig()
        self.client = client or genai.Client(
            api_key=settings.gemini_api_key,
            http_options={"timeout": self.config.request_timeout_ms},
        )
        if tools is None:
            self.tools: list[GoogleSearchTool] = [{"type": "google_search"}]
        else:
            self.tools = tools

    def _create_interaction(
        self,
        *,
        current_input: str,
        previous_interaction_id: str | None,
        tools: list[GoogleSearchTool] | None,
    ) -> interactions.Interaction:
        generation_config = GenerationConfigParam(
            temperature=self.config.temperature,
            top_p=self.config.top_p,
            max_output_tokens=self.config.max_output_tokens,
            thinking_summaries=self.config.thinking_summaries,
            thinking_level=self.config.thinking_level,
        )

        if previous_interaction_id is None:
            if tools is None:
                return self.client.interactions.create(
                    model=self.config.model,
                    input=current_input,
                    system_instruction=self.system_prompt,
                    response_format=MenuItemMacros.model_json_schema(),
                    response_mime_type="application/json",
                    generation_config=generation_config,
                )
            return self.client.interactions.create(
                model=self.config.model,
                input=current_input,
                system_instruction=self.system_prompt,
                response_format=MenuItemMacros.model_json_schema(),
                response_mime_type="application/json",
                generation_config=generation_config,
                tools=tools,
            )

        if tools is None:
            return self.client.interactions.create(
                model=self.config.model,
                input=current_input,
                previous_interaction_id=previous_interaction_id,
                system_instruction=self.system_prompt,
                response_format=MenuItemMacros.model_json_schema(),
                response_mime_type="application/json",
                generation_config=generation_config,
            )
        return self.client.interactions.create(
            model=self.config.model,
            input=current_input,
            previous_interaction_id=previous_interaction_id,
            system_instruction=self.system_prompt,
            response_format=MenuItemMacros.model_json_schema(),
            response_mime_type="application/json",
            generation_config=generation_config,
            tools=tools,
        )

    @staticmethod
    def _is_timeout_error(exc: Exception) -> bool:
        return "timeout" in exc.__class__.__name__.lower()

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
        use_search_tools = bool(self.tools)

        for attempt in range(1, self.config.max_attempts + 1):
            llm_start_ns = time.perf_counter_ns()
            logger.info(
                "Attempt {}/{} item='{}' venue='{}' use_search_tools={}",
                attempt,
                self.config.max_attempts,
                input_data.item_name,
                input_data.venue_name,
                use_search_tools,
            )
            try:
                response = await asyncio.to_thread(
                    self._create_interaction,
                    current_input=current_input,
                    previous_interaction_id=previous_interaction_id,
                    tools=self.tools if use_search_tools else None,
                )
            except Exception as exc:  # noqa: BLE001
                logger.warning(
                    "Macro resolver request failed on attempt {}/{}: {}",
                    attempt,
                    self.config.max_attempts,
                    exc.__class__.__name__,
                )
                if self._is_timeout_error(exc):
                    if self.config.disable_search_on_timeout and use_search_tools:
                        use_search_tools = False
                        previous_interaction_id = None
                        logger.warning(
                            "Switching to tool-free retry after timeout (item='{}')",
                            input_data.item_name,
                        )
                    if attempt < self.config.max_attempts:
                        backoff_s = min(
                            8.0,
                            self.config.retry_backoff_base_s * (2 ** (attempt - 1)),
                        )
                        logger.warning(
                            "Sleeping {:.1f}s before retry (item='{}')",
                            backoff_s,
                            input_data.item_name,
                        )
                        await asyncio.sleep(backoff_s)
                current_input = (
                    f"{initial_input}\n\nrequest_error:{exc.__class__.__name__}\n"
                    f"{RETRY_MESSAGE}"
                )
                continue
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

    def _parse_macros(self, raw_text: str) -> MenuItemMacros | None:
        try:
            return MenuItemMacros.model_validate_json(raw_text)
        except ValidationError as exc:
            macros = self._fallback_parse_macros(raw_text)
            if macros is not None:
                return macros

            recovered = self._recover_from_partial_json(raw_text)
            if recovered is not None:
                logger.warning(
                    "Recovered macros from partial JSON response (confidence={:.2f}).",
                    recovered.confidence,
                )
                return recovered

            logger.warning("JSON parsing error: {}", exc)
            return None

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

    def _recover_from_partial_json(self, raw_text: str) -> MenuItemMacros | None:
        text = self._strip_fenced_json(raw_text.strip())
        if text.startswith("{{") and text.endswith("}}"):
            text = text[1:-1].strip()
        if not text.startswith("{"):
            return None

        calories = self._extract_number_value(text, "calories")
        protein_g = self._extract_number_value(text, "protein_g")
        carbs_g = self._extract_number_value(text, "carbs_g")
        fat_g = self._extract_number_value(text, "fat_g")
        if calories is None or protein_g is None or carbs_g is None or fat_g is None:
            return None

        confidence = self._extract_number_value(text, "confidence")
        if confidence is None:
            confidence = 0.35
        confidence = max(0.0, min(1.0, confidence))

        thought_process = self._extract_thought_process(text)
        if thought_process is None:
            thought_process = "Recovered estimate from partial model JSON output."

        sources = self._extract_sources(text)[:3]
        warnings = ["partial_json_recovered"]

        try:
            return MenuItemMacros(
                calories=max(0, round(calories)),
                protein_g=max(0.0, float(protein_g)),
                carbs_g=max(0.0, float(carbs_g)),
                fat_g=max(0.0, float(fat_g)),
                confidence=confidence,
                thought_process=thought_process,
                warnings=warnings,
                errors=[],
                sources=sources,
                serving_basis="per_item",
            )
        except ValidationError:
            return None

    @staticmethod
    def _extract_number_value(text: str, field_name: str) -> float | None:
        match = re.search(
            rf'"{re.escape(field_name)}"\s*:\s*(-?\d+(?:\.\d+)?)',
            text,
        )
        if not match:
            return None
        try:
            return float(match.group(1))
        except ValueError:
            return None

    @staticmethod
    def _extract_thought_process(text: str) -> str | None:
        match = re.search(
            r'"thought_process"\s*:\s*"((?:[^"\\\\]|\\\\.)*)"',
            text,
        )
        if not match:
            return None
        raw = match.group(1)
        try:
            parsed = json.loads(f'"{raw}"')
        except json.JSONDecodeError:
            parsed = raw
        cleaned = str(parsed).strip()
        if not cleaned:
            return None
        return cleaned[:200]

    @staticmethod
    def _extract_sources(text: str) -> list[str]:
        urls = re.findall(r"https?://[^\s\"\\]+", text)
        deduped: list[str] = []
        seen: set[str] = set()
        for url in urls:
            cleaned = url.strip(".,);]}")
            if cleaned in seen:
                continue
            seen.add(cleaned)
            deduped.append(cleaned)
        return deduped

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
