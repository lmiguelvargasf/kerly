from abc import ABC, abstractmethod

from google.genai import interactions


class AbstractAgent[Input, Output](ABC):
    """Minimal base class for AI agents."""

    def __init__(self) -> None:
        self._last_interaction: interactions.Interaction | None = None

    @property
    def last_interaction(self) -> interactions.Interaction | None:
        return self._last_interaction

    @abstractmethod
    async def resolve(self, input_data: Input) -> Output:
        """Run the agent against the given input."""
