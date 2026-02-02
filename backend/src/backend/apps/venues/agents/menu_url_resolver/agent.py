import json
import time
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

import httpx
from google import genai
from google.genai import types
from loguru import logger
from pydantic import ValidationError

from backend.ai.abstract_agent import AbstractAgent
from backend.ai.constants import GeminiModel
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
class MenuUrlResolverConfig:
    """Configuration for the MenuUrlResolverAgent."""

    model: GeminiModel = GeminiModel.GEMINI_3_FLASH_PREVIEW
    temperature: float = 0.2
    top_p: float = 0.9
    thinking_level: types.ThinkingLevel = types.ThinkingLevel.MINIMAL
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


class _ResponseOutput(Protocol):
    type: str
    text: str


class MenuUrlResolverAgent(AbstractAgent[VenueModel, MenuUrlResolution]):
    """Agent for discovering and validating restaurant menu URLs."""

    def __init__(
        self,
        config: MenuUrlResolverConfig | None = None,
        client: genai.Client | None = None,
        http_client: httpx.AsyncClient | None = None,
        system_prompt: str | None = None,
        tools: list[dict[str, str]] | None = None,
    ) -> None:
        """Initialize the agent with configuration and LLM client.

        Args:
            config: Agent configuration. Defaults to MenuUrlResolverConfig().
            client: Optional AI client for reuse across runs.
            http_client: Optional HTTP client for reuse across runs.
            system_prompt: Optional prompt override.
            tools: Optional tool list override.
        """
        super().__init__()
        self.config = config or MenuUrlResolverConfig()
        self.client = client or genai.Client()
        self.http_client = http_client
        self.tools = tools or [
            {"type": "url_context"},
            {"type": "google_search"},
        ]
        self.system_prompt = system_prompt or self._load_system_prompt()

    def _load_system_prompt(self) -> str:
        """Load the system prompt from the prompt.md file."""
        prompt_path = Path(__file__).parent / "prompt.md"
        return prompt_path.read_text(encoding="utf-8")

    def _build_initial_input(self, venue: VenueModel) -> str:
        """Build the initial prompt input for the agent."""
        return f"""
Target Restaurant: {venue.name}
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
        current_input = self._build_initial_input(venue)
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
            llm_start = time.perf_counter()
            response = self.client.interactions.create(
                model=self.config.model,
                input=current_input,
                previous_interaction_id=previous_interaction_id,
                tools=self.tools,
                system_instruction=self.system_prompt,
                response_format=MenuUrlResolution.model_json_schema(),
                generation_config={
                    "temperature": self.config.temperature,
                    "top_p": self.config.top_p,
                    "max_output_tokens": self.config.max_output_tokens,
                    "thinking_summaries": "none",
                    "thinking_level": self.config.thinking_level,
                },
            )
            self._last_interaction = response
            llm_elapsed = time.perf_counter() - llm_start
            logger.info("LLM call time: {:.2f}s", llm_elapsed)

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
        outputs: Sequence[_ResponseOutput] | None,
    ) -> str | None:
        if outputs is None:
            return None
        text_output = next((o for o in outputs if o.type == "text"), None)
        if text_output is None:
            return None
        return text_output.text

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
