import sys
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from google.genai import interactions


@dataclass(frozen=True, slots=True)
class InteractionTiming:
    started_at_ns: int
    ended_at_ns: int

    @property
    def duration_ns(self) -> int:
        return self.ended_at_ns - self.started_at_ns

    @property
    def duration_seconds(self) -> float:
        return self.duration_ns / 1_000_000_000

    @property
    def duration_ms(self) -> float:
        return self.duration_ns / 1_000_000


class PromptPathError(RuntimeError):
    def __init__(self, module_name: str) -> None:
        super().__init__(f"Missing module file for prompt path: {module_name}.")


class AbstractAgent[Input, Output](ABC):
    """Minimal base class for AI agents."""

    def __init__(self) -> None:
        self._last_interaction: interactions.Interaction | None = None
        self._last_interaction_timing: InteractionTiming | None = None

    @property
    def last_interaction(self) -> interactions.Interaction | None:
        return self._last_interaction

    @property
    def last_interaction_timing(self) -> InteractionTiming | None:
        return self._last_interaction_timing

    @property
    def last_interaction_latency_seconds(self) -> float | None:
        if self._last_interaction_timing is None:
            return None
        return self._last_interaction_timing.duration_seconds

    @property
    def last_interaction_latency_ms(self) -> float | None:
        if self._last_interaction_timing is None:
            return None
        return self._last_interaction_timing.duration_ms

    def _record_interaction(
        self, interaction: interactions.Interaction, started_at_ns: int
    ) -> InteractionTiming:
        timing = InteractionTiming(
            started_at_ns=started_at_ns, ended_at_ns=time.perf_counter_ns()
        )
        self._last_interaction = interaction
        self._last_interaction_timing = timing
        return timing

    @property
    def prompt_path(self) -> Path:
        """Return the path to the system prompt file for this agent."""
        module = sys.modules.get(self.__class__.__module__)
        if module is None or module.__file__ is None:
            raise PromptPathError(self.__class__.__module__)
        return Path(module.__file__).parent / "prompt.md"

    def _load_system_prompt(self) -> str:
        """Load the system prompt from the prompt file."""
        return self._read_prompt(self.prompt_path)

    @staticmethod
    @cache
    def _read_prompt(prompt_path: Path) -> str:
        return prompt_path.read_text(encoding="utf-8")

    @abstractmethod
    async def resolve(self, input_data: Input) -> Output:
        """Run the agent against the given input."""
