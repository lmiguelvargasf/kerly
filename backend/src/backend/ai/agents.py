from abc import ABC, abstractmethod


class AbstractAgent[Input, Output](ABC):
    """Minimal base class for AI agents."""

    def __init__(self) -> None:
        self._last_interaction: object | None = None

    @property
    def last_interaction(self) -> object | None:
        return self._last_interaction

    @abstractmethod
    async def resolve(self, input_data: Input) -> Output:
        """Run the agent against the given input."""
