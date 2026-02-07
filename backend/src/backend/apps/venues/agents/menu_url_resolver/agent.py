import json
import time
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Literal, TypedDict

import httpx
from google import genai
from google.genai.interactions import GenerationConfigParam, ThinkingLevel
from loguru import logger
from pydantic import ValidationError

from backend.ai.abstract_agent import AbstractAgent
from backend.ai.agent_config import AgentConfig
from backend.apps.venues.models import VenueModel

from .messages import (
    BLOCKED_DOMAIN_MESSAGE,
    DEFAULT_THOUGHT_PROCESS,
    INVALID_JSON_MESSAGE,
    NEXT_STEP_MESSAGE,
    URL_ERROR_STATUS_MESSAGE,
    URL_UNREACHABLE_MESSAGE,
)
from .schemas import MenuUrlResolution


@dataclass(frozen=True, slots=True)
class MenuUrlResolverConfig(AgentConfig):
    """Configuration for the MenuUrlResolverAgent."""

    temperature: float = 0.2
    top_p: float = 0.9
    thinking_level: ThinkingLevel = "minimal"
    max_output_tokens: int = 512
    max_attempts: int = 5
    http_timeout: float = 5.0
    banned_domains: list[str] = field(
        default_factory=lambda: [
            "beyondmenu.com",
            "grubhub.com",
            "ubereats.com",
            "doordash.com",
            "postmates.com",
            "seamless.com",
            "caviar.com",
        ]
    )


class _GoogleSearchTool(TypedDict):
    type: Literal["google_search"]


class _UrlContextTool(TypedDict):
    type: Literal["url_context"]


class MenuUrlResolverAgent(
    AbstractAgent[VenueModel, MenuUrlResolution, MenuUrlResolverConfig]
):
    """Agent for discovering and validating restaurant menu URLs."""

    def __init__(
        self,
        config: MenuUrlResolverConfig | None = None,
        client: genai.Client | None = None,
        http_client: httpx.AsyncClient | None = None,
        system_prompt: str | None = None,
        tools: list[_UrlContextTool | _GoogleSearchTool] | None = None,
    ) -> None:
        super().__init__(system_prompt=system_prompt)
        self.config = config or MenuUrlResolverConfig()
        self.client = client or genai.Client()
        self.http_client = http_client
        if tools is None:
            self.tools: list[_UrlContextTool | _GoogleSearchTool] = [
                {"type": "url_context"},
                {"type": "google_search"},
            ]
        else:
            self.tools = tools

    def _build_initial_input(self, venue: VenueModel) -> str:
        """Build the initial prompt input for the agent."""
        return f"""Target Restaurant: {venue.name}
Address: {venue.full_address}
"""

    async def resolve(self, input_data: VenueModel) -> MenuUrlResolution:
        """Resolve the menu URL for a venue using multi-turn agent interaction.

        Args:
            input_data: The venue model to resolve the menu URL for.

        Returns:
            MenuUrlResolution: The resolved menu URL and thought process.
        """
        venue = input_data
        initial_input = self._build_initial_input(venue)
        self.initial_input = initial_input
        current_input = initial_input
        previous_interaction_id = None
        final_menu_url = None
        last_thought_process = DEFAULT_THOUGHT_PROCESS

        if self.http_client is None:
            async with httpx.AsyncClient(
                timeout=self.config.http_timeout, follow_redirects=True
            ) as http_client:
                final_menu_url, last_thought_process = await self._run_attempts(
                    http_client=http_client,
                    current_input=current_input,
                    previous_interaction_id=previous_interaction_id,
                    final_menu_url=final_menu_url,
                    last_thought_process=last_thought_process,
                )
        else:
            final_menu_url, last_thought_process = await self._run_attempts(
                http_client=self.http_client,
                current_input=current_input,
                previous_interaction_id=previous_interaction_id,
                final_menu_url=final_menu_url,
                last_thought_process=last_thought_process,
            )

        return MenuUrlResolution(
            menu_url=final_menu_url, thought_process=last_thought_process
        )

    async def _run_attempts(
        self,
        *,
        http_client: httpx.AsyncClient,
        current_input: str,
        previous_interaction_id: str | None,
        final_menu_url: str | None,
        last_thought_process: str,
    ) -> tuple[str | None, str]:
        for attempt in range(1, self.config.max_attempts + 1):
            llm_start_ns = time.perf_counter_ns()
            if previous_interaction_id is None:
                response = self.client.interactions.create(
                    model=self.config.model,
                    input=current_input,
                    tools=self.tools,
                    system_instruction=self.system_prompt,
                    response_format=MenuUrlResolution.model_json_schema(),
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
                    response_format=MenuUrlResolution.model_json_schema(),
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

            response_text = self._extract_text_output(response.outputs)
            if response_text is None:
                continue

            resolution = self._parse_resolution(response_text)
            if resolution is None:
                current_input = INVALID_JSON_MESSAGE
                continue

            candidate_url = resolution.menu_url
            thought = resolution.thought_process or last_thought_process
            last_thought_process = thought

            if self._is_banned_domain(candidate_url):
                logger.warning(
                    "Security intercept: blocked banned domain '{}'",
                    candidate_url,
                )
                current_input = BLOCKED_DOMAIN_MESSAGE.format(
                    candidate_url=candidate_url
                )
                continue

            logger.info("Attempt {} thought: {}", attempt, thought)
            logger.info("Candidate URL: {}", candidate_url)

            if not candidate_url:
                if attempt < self.config.max_attempts:
                    current_input = NEXT_STEP_MESSAGE
                    continue
                logger.info("No menu URL found after all attempts.")
                break

            try:
                is_valid = await self._validate_url(http_client, candidate_url)
                if is_valid:
                    final_menu_url = candidate_url
                    logger.info("Valid menu URL found: {}", final_menu_url)
                    break
                current_input = URL_ERROR_STATUS_MESSAGE.format(
                    candidate_url=candidate_url
                )
            except httpx.HTTPError:
                current_input = URL_UNREACHABLE_MESSAGE.format(
                    candidate_url=candidate_url
                )

        return final_menu_url, last_thought_process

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

    def _parse_resolution(self, raw_text: str) -> MenuUrlResolution | None:
        try:
            return MenuUrlResolution.model_validate_json(raw_text)
        except ValidationError as exc:
            resolution = self._fallback_parse_resolution(raw_text)
            if resolution is None:
                logger.warning("JSON parsing error: {}", exc)
            return resolution

    def _fallback_parse_resolution(self, raw_text: str) -> MenuUrlResolution | None:
        """Try to recover a partial response if the model misses a field."""
        try:
            data = json.loads(raw_text)
        except json.JSONDecodeError:
            return None

        if not isinstance(data, dict):
            return None

        if "menu_url" not in data:
            return None

        if "thought_process" not in data:
            data["thought_process"] = DEFAULT_THOUGHT_PROCESS

        try:
            return MenuUrlResolution.model_validate(data)
        except ValidationError:
            return None

    def _is_banned_domain(self, url: str | None) -> bool:
        """Check if a URL is from a banned domain.

        Args:
            url: The URL to check.

        Returns:
            bool: True if the URL is from a banned domain, False otherwise.
        """
        if not url:
            return False
        return any(banned in url.lower() for banned in self.config.banned_domains)

    async def _validate_url(self, client: httpx.AsyncClient, url: str) -> bool:
        """Validate that a URL is accessible.

        Args:
            client: The async HTTP client.
            url: The URL to validate.

        Returns:
            bool: True if the URL is accessible (2xx status), False otherwise.
        """
        res = await client.head(url)
        if res.status_code == 405:
            res = await client.get(url)
        return res.is_success
