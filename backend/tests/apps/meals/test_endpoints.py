from collections.abc import AsyncIterator
from decimal import Decimal

import pytest
from advanced_alchemy.extensions.litestar import SQLAlchemyAsyncConfig
from litestar import Litestar
from litestar.status_codes import (
    HTTP_200_OK,
    HTTP_404_NOT_FOUND,
    HTTP_429_TOO_MANY_REQUESTS,
)
from litestar.testing import AsyncTestClient
from sqlalchemy import select

from backend.application import create_app
from backend.apps import models as app_models
from backend.apps.llmops.models import RunModel
from backend.apps.meals.agents.meal_recommender.schemas import MealRecommendationOutput
from backend.apps.meals.errors import MealRecommendationGenerationError
from backend.apps.venues.models import (
    MenuItemMacroStatus,
    MenuItemModel,
    VenueCategory,
    VenueModel,
)
from backend.config.alchemy import build_connection_string, session_config
from backend.config.base import settings


class _StubConfig:
    model = "gemini-stub"


class _SuccessStubAgent:
    config = _StubConfig()

    async def resolve(self, _input_data):
        return MealRecommendationOutput(
            recommended_menu_item_id=1,
            alternative_menu_item_ids=[2, 3, 4, 5, 6],
            explanation="Selected for strong protein-to-calorie profile and proximity.",
            warnings=[],
        )


class _FailureStubAgent:
    config = _StubConfig()

    async def resolve(self, _input_data):
        raise MealRecommendationGenerationError("recommendation_generation_failed")


class _CaptureInputStubAgent:
    config = _StubConfig()

    def __init__(self) -> None:
        self.last_input = None

    async def resolve(self, input_data):
        self.last_input = input_data
        return MealRecommendationOutput(
            recommended_menu_item_id=1,
            alternative_menu_item_ids=[2, 3, 4, 5, 6],
            explanation="Selected with user context considered.",
            warnings=[],
        )


@pytest.fixture
async def meals_client(
    db_schema: None,
) -> AsyncIterator[AsyncTestClient[Litestar]]:
    config = SQLAlchemyAsyncConfig(
        connection_string=build_connection_string(db_name=settings.postgres_test_db),
        session_config=session_config,
        metadata=app_models.metadata,
        create_all=False,
    )
    app = create_app(
        use_sqlalchemy_plugin=True,
        enable_admin=False,
        alchemy_config_override=config,
    )
    async with AsyncTestClient(app=app) as client:
        yield client


async def _seed_candidates(db_sessionmaker) -> None:
    async with db_sessionmaker() as session:
        venues = [
            VenueModel(
                yelp_id="rec-venue-1",
                name="Protein Spot",
                category=VenueCategory.RESTAURANT,
                latitude=37.7749,
                longitude=-122.4194,
                address1="1 Market St",
                city="San Francisco",
                state="CA",
                zip_code="94105",
                country="US",
            ),
            VenueModel(
                yelp_id="rec-venue-2",
                name="Lean Kitchen",
                category=VenueCategory.RESTAURANT,
                latitude=37.7751,
                longitude=-122.4192,
                address1="2 Market St",
                city="San Francisco",
                state="CA",
                zip_code="94105",
                country="US",
            ),
        ]
        session.add_all(venues)
        await session.flush()

        items = [
            MenuItemModel(
                id=1,
                venue_id=venues[0].id,
                position=0,
                name="Chicken Bowl",
                description="Chicken, rice, greens",
                price=Decimal("14.50"),
                calories=620,
                protein_g=Decimal("42.0"),
                carbs_g=Decimal("58.0"),
                fat_g=Decimal("18.0"),
                macro_status=MenuItemMacroStatus.VALIDATED,
            ),
            MenuItemModel(
                id=2,
                venue_id=venues[0].id,
                position=1,
                name="Steak Plate",
                description="Steak with potatoes",
                price=Decimal("18.00"),
                calories=780,
                protein_g=Decimal("48.0"),
                carbs_g=Decimal("52.0"),
                fat_g=Decimal("32.0"),
                macro_status=MenuItemMacroStatus.VALIDATED,
            ),
            MenuItemModel(
                id=3,
                venue_id=venues[1].id,
                position=0,
                name="Salmon Salad",
                description="Salmon and greens",
                price=Decimal("16.75"),
                calories=540,
                protein_g=Decimal("36.0"),
                carbs_g=Decimal("30.0"),
                fat_g=Decimal("24.0"),
                macro_status=MenuItemMacroStatus.VALIDATED,
            ),
            MenuItemModel(
                id=4,
                venue_id=venues[1].id,
                position=1,
                name="Turkey Wrap",
                description="Turkey, vegetables, whole grain wrap",
                price=Decimal("13.25"),
                calories=510,
                protein_g=Decimal("34.0"),
                carbs_g=Decimal("45.0"),
                fat_g=Decimal("14.0"),
                macro_status=MenuItemMacroStatus.VALIDATED,
            ),
            MenuItemModel(
                id=5,
                venue_id=venues[0].id,
                position=2,
                name="Tofu Rice Bowl",
                description="Tofu, rice, broccoli",
                price=Decimal("12.00"),
                calories=500,
                protein_g=Decimal("30.0"),
                carbs_g=Decimal("55.0"),
                fat_g=Decimal("12.0"),
                macro_status=MenuItemMacroStatus.VALIDATED,
            ),
            MenuItemModel(
                id=6,
                venue_id=venues[1].id,
                position=2,
                name="Shrimp Plate",
                description="Shrimp, quinoa, greens",
                price=Decimal("17.25"),
                calories=560,
                protein_g=Decimal("38.0"),
                carbs_g=Decimal("44.0"),
                fat_g=Decimal("16.0"),
                macro_status=MenuItemMacroStatus.VALIDATED,
            ),
        ]
        session.add_all(items)
        await session.commit()


async def test_meal_recommendation_endpoint_happy_path(
    meals_client: AsyncTestClient[Litestar],
    db_sessionmaker,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    await _seed_candidates(db_sessionmaker)
    monkeypatch.setattr(
        "backend.apps.meals.recommendation.service._build_default_agent",
        _SuccessStubAgent,
    )

    response = await meals_client.post(
        "/api/meals/recommendation",
        json={
            "latitude": 37.7749,
            "longitude": -122.4194,
            "meal_type": "lunch",
            "limit_candidates": 200,
        },
    )

    assert response.status_code == HTTP_200_OK
    payload = response.json()
    assert payload["recommended"]["menu_item_id"] == 1
    assert payload["recommended"]["description"] == "Chicken, rice, greens"
    assert payload["recommended"]["venue"]["address1"] == "1 Market St"
    assert payload["explanation"]
    assert len(payload["alternatives"]) == 3
    assert payload["alternatives"][0]["description"] is not None
    assert payload["warnings"] is not None
    assert "alternatives_limited" in payload["warnings"]

    venue_ids = [payload["recommended"]["venue"]["id"]] + [
        alternative["venue"]["id"] for alternative in payload["alternatives"]
    ]
    for venue_id in set(venue_ids):
        assert venue_ids.count(venue_id) <= 2

    async with db_sessionmaker() as session:
        run = await session.scalar(
            select(RunModel).where(RunModel.feature == "meal_recommendation")
        )

    assert run is not None
    assert run.input_json is not None
    assert run.input_json["request"]["latitude"] == 37.7749


async def test_meal_recommendation_root_endpoint_removed(
    meals_client: AsyncTestClient[Litestar],
) -> None:
    response = await meals_client.post(
        "/api/meals",
        json={
            "latitude": 37.7749,
            "longitude": -122.4194,
            "meal_type": "lunch",
            "limit_candidates": 200,
        },
    )

    assert response.status_code == HTTP_404_NOT_FOUND


async def test_meal_recommendation_returns_404_when_no_candidates(
    meals_client: AsyncTestClient[Litestar],
) -> None:
    response = await meals_client.post(
        "/api/meals/recommendation",
        json={
            "latitude": 0.0,
            "longitude": 0.0,
            "meal_type": "dinner",
            "limit_candidates": 200,
        },
    )

    assert response.status_code == HTTP_404_NOT_FOUND
    assert response.json()["detail"] == "no_recommendation_candidates"


async def test_meal_recommendation_returns_404_when_agent_fails(
    meals_client: AsyncTestClient[Litestar],
    db_sessionmaker,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    await _seed_candidates(db_sessionmaker)
    monkeypatch.setattr(
        "backend.apps.meals.recommendation.service._build_default_agent",
        _FailureStubAgent,
    )

    response = await meals_client.post(
        "/api/meals/recommendation",
        json={
            "latitude": 37.7749,
            "longitude": -122.4194,
            "meal_type": "lunch",
            "limit_candidates": 200,
        },
    )

    assert response.status_code == HTTP_404_NOT_FOUND
    assert response.json()["detail"] == "recommendation_generation_failed"


async def test_meal_recommendation_public_rate_limit_above_default_anonymous(
    meals_client: AsyncTestClient[Litestar],
) -> None:
    payload = {
        "latitude": 0.0,
        "longitude": 0.0,
        "meal_type": "lunch",
        "limit_candidates": 200,
    }

    for _ in range(12):
        response = await meals_client.post("/api/meals/recommendation", json=payload)
        assert response.status_code != HTTP_429_TOO_MANY_REQUESTS


async def test_meal_recommendation_passes_user_context_to_agent(
    meals_client: AsyncTestClient[Litestar],
    db_sessionmaker,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    await _seed_candidates(db_sessionmaker)
    stub_agent = _CaptureInputStubAgent()
    monkeypatch.setattr(
        "backend.apps.meals.recommendation.service._build_default_agent",
        lambda: stub_agent,
    )

    response = await meals_client.post(
        "/api/meals/recommendation",
        json={
            "latitude": 37.7749,
            "longitude": -122.4194,
            "meal_type": "lunch",
            "limit_candidates": 200,
            "user_context": "I want something light but high protein.",
        },
    )

    assert response.status_code == HTTP_200_OK
    assert stub_agent.last_input is not None
    assert (
        stub_agent.last_input.user_context == "I want something light but high protein."
    )
