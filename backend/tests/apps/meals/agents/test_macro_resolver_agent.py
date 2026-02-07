from collections.abc import Sequence
from dataclasses import dataclass
from typing import cast

from google import genai

from backend.apps.meals.agents.macro_resolver.agent import (
    MacroResolverAgent,
    MacroResolverConfig,
    MacroResolverInput,
)
from backend.apps.meals.agents.macro_resolver.schemas import MenuItemMacros


@dataclass
class _FakeOutput:
    type: str
    text: str = ""


@dataclass
class _FakeResponse:
    outputs: list[_FakeOutput]
    id: str | None = None


class _FakeInteractions:
    def __init__(self, responses: Sequence[_FakeResponse]) -> None:
        self._responses = list(responses)
        self.calls: list[dict[str, object]] = []

    def create(self, **kwargs: object) -> _FakeResponse:
        self.calls.append(kwargs)
        if not self._responses:
            raise AssertionError
        return self._responses.pop(0)


class _FakeClient:
    def __init__(self, responses: Sequence[_FakeResponse]) -> None:
        self.interactions = _FakeInteractions(responses)


def _input() -> MacroResolverInput:
    return MacroResolverInput(
        item_name="Chicken Burrito",
        item_description="Flour tortilla, chicken, rice, beans, cheese",
        venue_name="Test Venue",
    )


def _valid_json(*, confidence: float = 0.78) -> str:
    return (
        "{"
        '"calories":640,'
        '"protein_g":32.0,'
        '"carbs_g":58.0,'
        '"fat_g":24.0,'
        f'"confidence":{confidence},'
        '"thought_process":"Estimated from comparable menu items and ingredients.",'
        '"warnings":[],'
        '"errors":[],'
        '"sources":["https://example.com"],'
        '"serving_basis":"per_item"'
        "}"
    )


async def test_macro_resolver_agent_returns_schema_object() -> None:
    client = _FakeClient(
        [_FakeResponse(outputs=[_FakeOutput(type="text", text=_valid_json())])]
    )
    agent = MacroResolverAgent(client=cast(genai.Client, client))

    result = await agent.resolve(_input())

    assert isinstance(result, MenuItemMacros)
    assert not isinstance(result, tuple)
    assert result.calories == 640
    assert result.thought_process.startswith("Estimated")
    assert client.interactions.calls[0]["tools"] == [{"type": "google_search"}]


async def test_macro_resolver_agent_retries_after_invalid_json() -> None:
    client = _FakeClient(
        [
            _FakeResponse(
                outputs=[_FakeOutput(type="text", text="not-json")],
                id="interaction-1",
            ),
            _FakeResponse(
                outputs=[_FakeOutput(type="text", text=_valid_json(confidence=0.6))],
                id="interaction-2",
            ),
        ]
    )
    agent = MacroResolverAgent(
        config=MacroResolverConfig(max_attempts=3),
        client=cast(genai.Client, client),
    )

    result = await agent.resolve(_input())

    assert result.confidence == 0.6
    assert len(client.interactions.calls) == 2
    assert client.interactions.calls[1]["previous_interaction_id"] == "interaction-1"


async def test_macro_resolver_agent_parses_fenced_json() -> None:
    fenced_json = f"```json\n{_valid_json()}\n```"
    client = _FakeClient(
        [_FakeResponse(outputs=[_FakeOutput(type="text", text=fenced_json)])]
    )
    agent = MacroResolverAgent(client=cast(genai.Client, client))

    result = await agent.resolve(_input())

    assert result.serving_basis == "per_item"
    assert len(client.interactions.calls) == 1


async def test_macro_resolver_agent_returns_empty_payload_on_exhaustion() -> None:
    client = _FakeClient(
        [
            _FakeResponse(outputs=[_FakeOutput(type="tool_call", text="")]),
            _FakeResponse(outputs=[_FakeOutput(type="tool_call", text="")]),
        ]
    )
    agent = MacroResolverAgent(
        config=MacroResolverConfig(max_attempts=2),
        client=cast(genai.Client, client),
    )

    result = await agent.resolve(_input())

    assert result.confidence == 0.0
    assert result.calories == 0
    assert result.protein_g == 0.0
    assert result.carbs_g == 0.0
    assert result.fat_g == 0.0
    assert result.warnings == ["no_macro_data_extracted"]
    assert result.errors == ["resolve_error:max_attempts_exhausted"]


async def test_macro_resolver_agent_recovers_from_truncated_json() -> None:
    truncated_json = (
        "{"
        '"calories":1000,'
        '"protein_g":42.5,'
        '"carbs_g":96.0,'
        '"fat_g":38.0,'
        '"confidence":0.67,'
        '"thought_process":"Used similar menu items and adjusted for portion size'
    )
    client = _FakeClient(
        [_FakeResponse(outputs=[_FakeOutput(type="text", text=truncated_json)])]
    )
    agent = MacroResolverAgent(client=cast(genai.Client, client))

    result = await agent.resolve(_input())

    assert result.calories == 1000
    assert result.protein_g == 42.5
    assert result.carbs_g == 96.0
    assert result.fat_g == 38.0
    assert result.confidence == 0.67
    assert result.warnings == ["partial_json_recovered"]
