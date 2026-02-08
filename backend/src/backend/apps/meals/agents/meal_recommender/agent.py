import asyncio
import json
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
from backend.apps.meals.errors import MealRecommendationGenerationError
from backend.config.base import settings

from .messages import (
    INVALID_ID_SELECTION_MESSAGE,
    INVALID_JSON_MESSAGE,
    NO_TEXT_OUTPUT_MESSAGE,
    RECOMMENDATION_ERROR,
    RETRY_MESSAGE,
)
from .schemas import MealRecommendationInput, MealRecommendationOutput


@dataclass(frozen=True, slots=True)
class MealRecommendationConfig(AgentConfig):
    model: str = GeminiModel.GEMINI_3_FLASH_PREVIEW
    temperature: float = 0.5
    top_p: float = 0.95
    thinking_level: ThinkingLevel = "low"
    max_output_tokens: int = 600
    max_attempts: int = 4
    request_timeout_ms: int = 45_000


class MealRecommendationAgent(
    AbstractAgent[
        MealRecommendationInput, MealRecommendationOutput, MealRecommendationConfig
    ]
):
    def __init__(
        self,
        config: MealRecommendationConfig | None = None,
        client: genai.Client | None = None,
        system_prompt: str | None = None,
        tools: list[GoogleSearchTool] | None = None,
    ) -> None:
        super().__init__(system_prompt=system_prompt)
        self.config = config or MealRecommendationConfig()
        self.client = client or genai.Client(
            api_key=settings.gemini_api_key,
            http_options={"timeout": self.config.request_timeout_ms},
        )
        self.tools = tools

    def _create_interaction(
        self,
        *,
        current_input: str,
        previous_interaction_id: str | None,
    ) -> interactions.Interaction:
        generation_config = GenerationConfigParam(
            temperature=self.config.temperature,
            top_p=self.config.top_p,
            max_output_tokens=self.config.max_output_tokens,
            thinking_summaries=self.config.thinking_summaries,
            thinking_level=self.config.thinking_level,
        )
        if previous_interaction_id is None:
            if self.tools is None:
                return self.client.interactions.create(
                    model=self.config.model,
                    input=current_input,
                    system_instruction=self.system_prompt,
                    response_format=MealRecommendationOutput.model_json_schema(),
                    response_mime_type="application/json",
                    generation_config=generation_config,
                )
            return self.client.interactions.create(
                model=self.config.model,
                input=current_input,
                system_instruction=self.system_prompt,
                response_format=MealRecommendationOutput.model_json_schema(),
                response_mime_type="application/json",
                generation_config=generation_config,
                tools=self.tools,
            )

        if self.tools is None:
            return self.client.interactions.create(
                model=self.config.model,
                input=current_input,
                previous_interaction_id=previous_interaction_id,
                system_instruction=self.system_prompt,
                response_format=MealRecommendationOutput.model_json_schema(),
                response_mime_type="application/json",
                generation_config=generation_config,
            )
        return self.client.interactions.create(
            model=self.config.model,
            input=current_input,
            previous_interaction_id=previous_interaction_id,
            system_instruction=self.system_prompt,
            response_format=MealRecommendationOutput.model_json_schema(),
            response_mime_type="application/json",
            generation_config=generation_config,
            tools=self.tools,
        )

    def _build_initial_input(self, input_data: MealRecommendationInput) -> str:
        payload = input_data.model_dump(mode="json")
        return json.dumps(payload, ensure_ascii=True)

    async def resolve(
        self, input_data: MealRecommendationInput
    ) -> MealRecommendationOutput:
        initial_input = self._build_initial_input(input_data)
        self.initial_input = initial_input
        current_input = initial_input
        previous_interaction_id = None
        candidate_ids = {candidate.menu_item_id for candidate in input_data.candidates}

        for attempt in range(1, self.config.max_attempts + 1):
            llm_start_ns = time.perf_counter_ns()
            logger.info(
                "Meal recommendation attempt {}/{} with {} candidates",
                attempt,
                self.config.max_attempts,
                len(candidate_ids),
            )

            try:
                response = await asyncio.to_thread(
                    self._create_interaction,
                    current_input=current_input,
                    previous_interaction_id=previous_interaction_id,
                )
            except Exception as exc:  # noqa: BLE001
                logger.warning(
                    "Meal recommendation request failed on attempt {}/{}: {}",
                    attempt,
                    self.config.max_attempts,
                    exc.__class__.__name__,
                )
                current_input = (
                    f"{initial_input}\n\nrequest_error:{exc.__class__.__name__}\n"
                    f"{RETRY_MESSAGE}"
                )
                continue
            timing = self._record_interaction(response, llm_start_ns)
            logger.info(
                "Meal recommendation LLM call time: {:.2f}s", timing.duration_seconds
            )

            if response.id:
                previous_interaction_id = response.id

            response_text = self._extract_text_output(response.outputs)
            if response_text is None:
                current_input = (
                    f"{initial_input}\n\n{NO_TEXT_OUTPUT_MESSAGE}\n{RETRY_MESSAGE}"
                )
                continue

            recommendation = self._parse_recommendation(response_text)
            if recommendation is None:
                current_input = (
                    f"{initial_input}\n\n{INVALID_JSON_MESSAGE}\n{RETRY_MESSAGE}"
                )
                continue

            if not self._is_valid_selection(recommendation, candidate_ids):
                current_input = (
                    f"{initial_input}\n\n{INVALID_ID_SELECTION_MESSAGE}\n"
                    f"{RETRY_MESSAGE}"
                )
                continue

            return recommendation

        raise MealRecommendationGenerationError(RECOMMENDATION_ERROR)

    def _parse_recommendation(self, raw_text: str) -> MealRecommendationOutput | None:
        try:
            return MealRecommendationOutput.model_validate_json(raw_text)
        except ValidationError as exc:
            recommendation = self._fallback_parse_recommendation(raw_text)
            if recommendation is None:
                logger.warning("Meal recommendation JSON parsing error: {}", exc)
            return recommendation

    def _fallback_parse_recommendation(
        self, raw_text: str
    ) -> MealRecommendationOutput | None:
        text = self._strip_fenced_json(raw_text.strip())
        if text.startswith("{{") and text.endswith("}}"):
            text = text[1:-1].strip()

        try:
            payload = json.loads(text)
        except json.JSONDecodeError:
            return None

        if not isinstance(payload, dict):
            return None

        payload.setdefault("alternative_menu_item_ids", [])
        payload.setdefault("warnings", [])

        try:
            return MealRecommendationOutput.model_validate(payload)
        except ValidationError:
            return None

    def _strip_fenced_json(self, text: str) -> str:
        if not text.startswith("```"):
            return text

        stripped = text
        if stripped.startswith("```json"):
            stripped = stripped.removeprefix("```json").strip()
        elif stripped.startswith("```"):
            stripped = stripped.removeprefix("```").strip()
        if stripped.endswith("```"):
            stripped = stripped.removesuffix("```").strip()
        return stripped

    def _is_valid_selection(
        self,
        recommendation: MealRecommendationOutput,
        candidate_ids: set[int],
    ) -> bool:
        if recommendation.recommended_menu_item_id not in candidate_ids:
            return False

        alt_ids = [
            candidate_id
            for candidate_id in recommendation.alternative_menu_item_ids
            if candidate_id != recommendation.recommended_menu_item_id
        ]
        if not all(candidate_id in candidate_ids for candidate_id in alt_ids):
            return False

        recommendation.alternative_menu_item_ids = alt_ids[:3]
        return True
