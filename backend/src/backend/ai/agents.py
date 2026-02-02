from abc import ABC, abstractmethod


class AbstractAgent[Input, Output](ABC):
    """Minimal base class for AI agents."""

    @abstractmethod
    async def resolve(self, input_data: Input) -> Output:
        """Run the agent against the given input."""
