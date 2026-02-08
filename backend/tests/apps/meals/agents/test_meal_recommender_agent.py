from collections.abc import Sequence
from dataclasses import dataclass
from typing import cast

import pytest
from google import genai

from backend.apps.meals.agents.meal_recommender.agent import (
    MealRecommendationAgent,
    MealRecommendationConfig,
)
from backend.apps.meals.agents.meal_recommender.messages import (
    SEAFOOD_ONLY_MISMATCH_MESSAGE,
)
from backend.apps.meals.agents.meal_recommender.schemas import (
    MealRecommendationCandidate,
    MealRecommendationInput,
    MealRecommendationOutput,
)
from backend.apps.meals.errors import MealRecommendationGenerationError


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


def _input() -> MealRecommendationInput:
    return MealRecommendationInput(
        latitude=37.7749,
        longitude=-122.4194,
        meal_type="lunch",
        candidates=[
            MealRecommendationCandidate(
                menu_item_id=101,
                name="Chicken Bowl",
                calories=620,
                protein_g=42,
                carbs_g=58,
                fat_g=18,
                distance_m=250,
                score=137.2,
                venue_name="Protein Spot",
            ),
            MealRecommendationCandidate(
                menu_item_id=102,
                name="Turkey Wrap",
                calories=510,
                protein_g=34,
                carbs_g=45,
                fat_g=14,
                distance_m=340,
                score=128.9,
                venue_name="Lean Kitchen",
            ),
        ],
    )


def _valid_json() -> str:
    return (
        "{"
        '"recommended_menu_item_id":101,'
        '"alternative_menu_item_ids":[102],'
        '"explanation":"Best protein-to-calorie option nearby.",'
        '"warnings":[]'
        "}"
    )


async def test_meal_recommender_agent_returns_schema_object() -> None:
    client = _FakeClient(
        [_FakeResponse(outputs=[_FakeOutput(type="text", text=_valid_json())])]
    )
    agent = MealRecommendationAgent(client=cast(genai.Client, client))

    result = await agent.resolve(_input())

    assert isinstance(result, MealRecommendationOutput)
    assert result.recommended_menu_item_id == 101


async def test_meal_recommender_agent_retries_on_invalid_ids() -> None:
    invalid_json = (
        "{"
        '"recommended_menu_item_id":999,'
        '"alternative_menu_item_ids":[102],'
        '"explanation":"Invalid selection",'
        '"warnings":[]'
        "}"
    )
    client = _FakeClient(
        [
            _FakeResponse(
                outputs=[_FakeOutput(type="text", text=invalid_json)], id="a1"
            ),
            _FakeResponse(
                outputs=[_FakeOutput(type="text", text=_valid_json())], id="a2"
            ),
        ]
    )
    agent = MealRecommendationAgent(
        config=MealRecommendationConfig(max_attempts=3),
        client=cast(genai.Client, client),
    )

    result = await agent.resolve(_input())

    assert result.recommended_menu_item_id == 101
    assert len(client.interactions.calls) == 2
    assert client.interactions.calls[1]["previous_interaction_id"] == "a1"


async def test_meal_recommender_agent_raises_on_exhausted_attempts() -> None:
    client = _FakeClient(
        [
            _FakeResponse(outputs=[_FakeOutput(type="text", text="not-json")]),
            _FakeResponse(outputs=[_FakeOutput(type="tool_call", text="")]),
        ]
    )
    agent = MealRecommendationAgent(
        config=MealRecommendationConfig(max_attempts=2),
        client=cast(genai.Client, client),
    )

    with pytest.raises(MealRecommendationGenerationError):
        await agent.resolve(_input())


async def test_meal_recommender_agent_retries_on_seafood_only_context() -> None:
    seafood_input = MealRecommendationInput(
        latitude=37.79394567582572,
        longitude=-122.4165243888163,
        meal_type="lunch",
        user_context="Want only seafood",
        candidates=[
            MealRecommendationCandidate(
                menu_item_id=101,
                name="Chicken Bowl",
                calories=620,
                protein_g=42,
                carbs_g=58,
                fat_g=18,
                distance_m=250,
                score=137.2,
                venue_name="Protein Spot",
            ),
            MealRecommendationCandidate(
                menu_item_id=102,
                name="Beef Teriyaki",
                calories=710,
                protein_g=40,
                carbs_g=62,
                fat_g=24,
                distance_m=340,
                score=126.0,
                venue_name="Lean Kitchen",
            ),
            MealRecommendationCandidate(
                menu_item_id=103,
                name="Grilled Salmon Plate",
                calories=590,
                protein_g=39,
                carbs_g=31,
                fat_g=22,
                distance_m=300,
                score=130.2,
                venue_name="Sea Table",
            ),
        ],
    )
    non_seafood_json = (
        "{"
        '"recommended_menu_item_id":101,'
        '"alternative_menu_item_ids":[102],'
        '"explanation":"Chosen for nutrition balance.",'
        '"warnings":[]'
        "}"
    )
    seafood_json = (
        "{"
        '"recommended_menu_item_id":103,'
        '"alternative_menu_item_ids":[101],'
        '"explanation":"Seafood option aligned with your request.",'
        '"warnings":[]'
        "}"
    )
    client = _FakeClient(
        [
            _FakeResponse(outputs=[_FakeOutput(type="text", text=non_seafood_json)]),
            _FakeResponse(outputs=[_FakeOutput(type="text", text=seafood_json)]),
        ]
    )
    agent = MealRecommendationAgent(
        config=MealRecommendationConfig(max_attempts=3),
        client=cast(genai.Client, client),
    )

    result = await agent.resolve(seafood_input)

    assert result.recommended_menu_item_id == 103
    assert len(client.interactions.calls) == 2
    retry_input = client.interactions.calls[1]["input"]
    assert isinstance(retry_input, str)
    assert SEAFOOD_ONLY_MISMATCH_MESSAGE in retry_input


async def test_agent_ignores_conflicting_preferred_id_for_seafood() -> None:
    seafood_input = MealRecommendationInput(
        latitude=37.79394567582572,
        longitude=-122.4165243888163,
        meal_type="lunch",
        user_context="Want only seafood",
        preferred_recommended_menu_item_id=101,
        candidates=[
            MealRecommendationCandidate(
                menu_item_id=101,
                name="Chicken Bowl",
                calories=620,
                protein_g=42,
                carbs_g=58,
                fat_g=18,
                distance_m=250,
                score=137.2,
                venue_name="Protein Spot",
            ),
            MealRecommendationCandidate(
                menu_item_id=103,
                name="Grilled Salmon Plate",
                calories=590,
                protein_g=39,
                carbs_g=31,
                fat_g=22,
                distance_m=300,
                score=130.2,
                venue_name="Sea Table",
            ),
        ],
    )
    seafood_json = (
        "{"
        '"recommended_menu_item_id":103,'
        '"alternative_menu_item_ids":[101],'
        '"explanation":"Seafood option aligned with your request.",'
        '"warnings":[]'
        "}"
    )
    client = _FakeClient(
        [_FakeResponse(outputs=[_FakeOutput(type="text", text=seafood_json)])]
    )
    agent = MealRecommendationAgent(client=cast(genai.Client, client))

    result = await agent.resolve(seafood_input)

    assert result.recommended_menu_item_id == 103
    assert len(client.interactions.calls) == 1
