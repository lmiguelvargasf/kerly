from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Literal

from google.genai.interactions import ThinkingLevel

from backend.ai.constants import GeminiModel


@dataclass(frozen=True, slots=True)
class AgentConfig(ABC):
    """Base configuration for LLM-backed agents."""

    model: str = GeminiModel.GEMINI_3_FLASH_PREVIEW
    thinking_summaries: Literal["none", "auto"] = "none"

    @property
    @abstractmethod
    def temperature(self) -> float:
        """LLM temperature for this agent."""
        raise NotImplementedError

    @property
    @abstractmethod
    def top_p(self) -> float:
        """LLM top-p value for this agent."""
        raise NotImplementedError

    @property
    @abstractmethod
    def thinking_level(self) -> ThinkingLevel:
        """LLM thinking level for this agent."""
        raise NotImplementedError
