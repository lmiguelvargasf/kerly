import json
import time
from dataclasses import dataclass, field
from pathlib import Path

import httpx
from google import genai
from google.genai import types
from loguru import logger
from pydantic import ValidationError

from backend.ai.constants import GeminiModel
from backend.apps.venues.models import VenueModel

from .schemas import MenuUrlResolution

INVALID_JSON_MESSAGE = (
    "Your JSON output was invalid. Please try again with the correct format."
)
BLOCKED_DOMAIN_MESSAGE = (
    "The URL {candidate_url} is on the BLOCKED/BANNED list. "
    "You are strictly forbidden from using generic marketplaces like BeyondMenu, "
    "GrubHub, or DoorDash. "
    "1. Discard this URL immediately. "
    "2. Return the next valid candidate from your search results. "
    "3. If no other candidates exist for this step, proceed to the NEXT Protocol Step."
)
NEXT_STEP_MESSAGE = (
    "You returned null, confirming no valid URL was found for the current step. "
    "IMMEDIATELY execute the NEXT step of the Execution Protocol "
    "(e.g., if you finished Official, start Social Media Search; "
    "if Social finished, start Yelp)."
)
URL_ERROR_STATUS_MESSAGE = (
    "The URL {candidate_url} returned an error status. "
    "Review your previous search results. "
    "If there is another valid candidate for the CURRENT Protocol Step, return it now. "
    "If you have exhausted all candidates for the current step, IMMEDIATELY proceed "
    "to the next Protocol Step."
)
URL_UNREACHABLE_MESSAGE = (
    "The URL {candidate_url} is unreachable. "
    "Try the next best candidate from your search list. "
    "If none remain, proceed to the next Protocol Step."
)


@dataclass(frozen=True, slots=True)
class MenuUrlResolverConfig:
    """Configuration for the MenuUrlResolverAgent."""

    model: GeminiModel = GeminiModel.GEMINI_3_FLASH_PREVIEW
    temperature: float = 0.2
    top_p: float = 0.9
    thinking_level: types.ThinkingLevel = types.ThinkingLevel.MINIMAL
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


class MenuUrlResolverAgent:
    """Agent for discovering and validating restaurant menu URLs."""

    def __init__(self, config: MenuUrlResolverConfig | None = None) -> None:
        """Initialize the agent with configuration and LLM client.

        Args:
            config: Agent configuration. Defaults to MenuUrlResolverConfig().
        """
        self.config = config or MenuUrlResolverConfig()
        self.client = genai.Client()
        self.tools = [
            {"type": "url_context"},
            {"type": "google_search"},
        ]
        self.system_prompt = self._load_system_prompt()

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

    async def resolve(self, venue: VenueModel) -> MenuUrlResolution:
        """Resolve the menu URL for a venue using multi-turn agent interaction.

        Args:
            venue: The venue model to resolve the menu URL for.

        Returns:
            MenuUrlResolution: The resolved menu URL and thought process.
        """
        current_input = self._build_initial_input(venue)
        previous_interaction_id = None
        final_menu_url = None
        last_thought_process = "No thought process available."

        async with httpx.AsyncClient(
            timeout=self.config.http_timeout, follow_redirects=True
        ) as http_client:
            for attempt in range(self.config.max_attempts):
                llm_start = time.perf_counter()
                interaction = self.client.interactions.create(
                    model=self.config.model,
                    input=current_input,
                    previous_interaction_id=previous_interaction_id,
                    tools=self.tools,
                    system_instruction=self.system_prompt,
                    response_format=MenuUrlResolution.model_json_schema(),
                    generation_config={
                        "temperature": self.config.temperature,
                        "top_p": self.config.top_p,
                        "thinking_summaries": "none",
                        "thinking_level": self.config.thinking_level,
                    },
                )
                llm_elapsed = time.perf_counter() - llm_start
                logger.info("LLM call time: {:.2f}s", llm_elapsed)

                # Extract and parse response
                if interaction.outputs is None:
                    break

                response_text = next(
                    (o for o in interaction.outputs if o.type == "text"), None
                )
                if response_text is None:
                    break

                try:
                    resolution = MenuUrlResolution.model_validate_json(
                        response_text.text
                    )
                except ValidationError as e:
                    resolution = self._fallback_parse_resolution(response_text.text)
                    if resolution is None:
                        logger.warning("JSON parsing error: {}", e)
                        current_input = INVALID_JSON_MESSAGE
                        continue

                candidate_url = resolution.menu_url
                thought = resolution.thought_process or last_thought_process
                last_thought_process = thought

                # Security check: block banned domains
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

                # If model returns null, move to next protocol step
                if not candidate_url:
                    if attempt < self.config.max_attempts - 1:
                        current_input = NEXT_STEP_MESSAGE
                        continue
                    logger.info("No menu URL found after all attempts.")
                    break

                # Validate URL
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

        return MenuUrlResolution(
            menu_url=final_menu_url, thought_process=last_thought_process
        )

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
            data["thought_process"] = "No thought process available."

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
        return res.is_success
