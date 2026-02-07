import inspect
import json
import time
from abc import ABC, abstractmethod
from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import date, datetime
from datetime import time as dt_time
from functools import cached_property
from pathlib import Path
from uuid import UUID

from google.genai import interactions
from sqlalchemy.ext.asyncio import AsyncSession

from backend.ai.agent_config import AgentConfig
from backend.apps.llmops.models import RunModel, RunStatus


def _json_default(value: object) -> object:
    if isinstance(value, (datetime, date, dt_time)):
        return value.isoformat()
    if isinstance(value, UUID):
        return str(value)
    return str(value)


def _to_jsonable(payload: dict[str, object] | None) -> dict[str, object] | None:
    if payload is None:
        return None
    try:
        return json.loads(json.dumps(payload, default=_json_default))
    except TypeError:
        return {"raw": str(payload)}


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


class AbstractAgent[Input, Output, ConfigT: AgentConfig](ABC):
    """Minimal base class for AI agents."""

    config: ConfigT

    def __init__(self, *, system_prompt: str | None = None) -> None:
        self._last_interaction: interactions.Interaction | None = None
        self._last_interaction_timing: InteractionTiming | None = None
        self._system_prompt_override = system_prompt
        self._initial_input: str | None = None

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

    @property
    def initial_input(self) -> str | None:
        return self._initial_input

    @initial_input.setter
    def initial_input(self, value: str) -> None:
        self._initial_input = value

    def _record_interaction(
        self, interaction: interactions.Interaction, started_at_ns: int
    ) -> InteractionTiming:
        timing = InteractionTiming(
            started_at_ns=started_at_ns, ended_at_ns=time.perf_counter_ns()
        )
        self._last_interaction = interaction
        self._last_interaction_timing = timing
        return timing

    def _extract_text_output(self, outputs: Sequence[object] | None) -> str | None:
        if outputs is None:
            return None
        for output in outputs:
            if getattr(output, "type", None) != "text":
                continue
            text = getattr(output, "text", None)
            if isinstance(text, str):
                return text
        return None

    @property
    def system_prompt(self) -> str:
        return self._system_prompt_override or self._system_prompt

    @cached_property
    def _system_prompt(self) -> str:
        """Load the system prompt from the prompt file."""
        prompt_path = Path(inspect.getfile(self.__class__)).parent / "prompt.md"
        return prompt_path.read_text(encoding="utf-8")

    @asynccontextmanager
    async def track_run(
        self,
        *,
        session: AsyncSession,
        stage: str,
        attempt: int,
        job: object | None = None,
    ) -> AsyncIterator[RunModel]:
        run = RunModel(
            stage=stage,
            attempt=attempt,
            model=self.config.model,
            prompt=self.system_prompt,
        )
        if job is not None:
            run.job = job
        session.add(run)
        await session.flush()
        try:
            yield run
            run.status = RunStatus.SUCCESS
        except Exception as exc:
            run.status = RunStatus.ERROR
            run.error_message = str(exc)
            raise
        finally:
            run.latency_ms = (
                int(self.last_interaction_latency_ms)
                if self.last_interaction_latency_ms is not None
                else None
            )
            run.input_json = {"text": self.initial_input}
            output_payload = (
                self.last_interaction.to_dict()
                if self.last_interaction is not None
                else None
            )
            run.output_json = _to_jsonable(output_payload)

    @abstractmethod
    async def resolve(self, input_data: Input) -> Output:
        """Run the agent against the given input."""
