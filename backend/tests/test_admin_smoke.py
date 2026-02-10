import json
import re
from collections.abc import AsyncIterator
from decimal import Decimal

import pytest
from argon2 import PasswordHasher
from litestar import Litestar
from litestar.testing import AsyncTestClient
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from backend.application import create_app
from backend.apps.llmops.models import RunModel, RunStatus
from backend.apps.meals.models import (
    MacroSyncFailedStage,
    MacroSyncJobModel,
    MacroSyncJobStatus,
)
from backend.apps.users.models import UserModel
from backend.apps.venues.models import (
    MenuItemMacroStatus,
    MenuItemModel,
    MenuSyncFailedStage,
    MenuSyncJobModel,
    MenuSyncStatus,
    VenueCategory,
    VenueModel,
)


@pytest.fixture
async def admin_test_client(
    db_engine,
) -> AsyncIterator[AsyncTestClient[Litestar]]:
    admin_engine = create_async_engine(
        db_engine.url,
        poolclass=NullPool,
    )
    test_app = create_app(
        use_sqlalchemy_plugin=False,
        enable_admin=True,
        admin_engine=admin_engine,
    )
    async with AsyncTestClient(app=test_app) as client:
        yield client
    await admin_engine.dispose()


async def test_admin_redirects_to_login_when_unauthenticated(
    admin_test_client: AsyncTestClient[Litestar],
) -> None:
    response = await admin_test_client.get("/admin", follow_redirects=False)
    assert response.status_code == 303
    assert "/admin/login" in response.headers["location"]


async def _login_admin(
    admin_test_client: AsyncTestClient[Litestar],
    db_sessionmaker,
) -> None:
    ph = PasswordHasher()
    async with db_sessionmaker() as session:
        session.add(
            UserModel(
                email="admin@example.com",
                password_hash=ph.hash("TestPassword123"),
                first_name="Admin",
                last_name="User",
                is_admin=True,
                is_active=True,
            )
        )
        await session.commit()

    response = await admin_test_client.post(
        "/admin/login",
        data={"username": "admin@example.com", "password": "TestPassword123"},
        follow_redirects=False,
    )
    assert response.status_code == 303


def _extract_kpi_value(body: str, key: str) -> str:
    pattern = (
        rf'data-card-key="{re.escape(key)}".*?'
        r'data-testid="kpi-value">([^<]+)<'
    )
    match = re.search(pattern, body, flags=re.DOTALL)
    assert match is not None
    return match.group(1).strip()


def _extract_pipeline_success_rate(body: str, key: str) -> int:
    pattern = (
        rf'data-pipeline-key="{re.escape(key)}".*?'
        r'data-testid="pipeline-success-rate">\s*(\d+)%'
    )
    match = re.search(pattern, body, flags=re.DOTALL)
    assert match is not None
    return int(match.group(1))


async def test_admin_login_success(
    admin_test_client: AsyncTestClient[Litestar],
    db_sessionmaker,
) -> None:
    await _login_admin(admin_test_client, db_sessionmaker)

    response = await admin_test_client.get("/admin")
    assert response.status_code == 200
    assert '<h1 class="kerly-dashboard-title">Dashboard</h1>' in response.text


async def test_admin_dashboard_renders_operational_metrics(
    admin_test_client: AsyncTestClient[Litestar],
    db_sessionmaker,
) -> None:
    await _login_admin(admin_test_client, db_sessionmaker)

    async with db_sessionmaker() as session:
        session.add_all(
            [
                UserModel(
                    email="active-operator@example.com",
                    password_hash="hash",
                    first_name="Active",
                    last_name="Operator",
                    is_admin=False,
                    is_active=True,
                ),
                UserModel(
                    email="inactive-operator@example.com",
                    password_hash="hash",
                    first_name="Inactive",
                    last_name="Operator",
                    is_admin=False,
                    is_active=False,
                ),
            ]
        )

        venue_a = VenueModel(
            yelp_id="dashboard-venue-a",
            name="Dashboard Venue A",
            category=VenueCategory.RESTAURANT,
            menu_url="https://example.com/menu-a",
            resolved_menu_url="https://example.com/resolved-menu-a",
            menu_items_ready_for_macro_sync=True,
            city="San Francisco",
            state="CA",
        )
        venue_b = VenueModel(
            yelp_id="dashboard-venue-b",
            name="Dashboard Venue B",
            category=VenueCategory.CAFE,
            menu_url="https://example.com/menu-b",
            resolved_menu_url=None,
            menu_items_ready_for_macro_sync=False,
            city="San Francisco",
            state="CA",
        )
        session.add_all([venue_a, venue_b])
        await session.flush()

        menu_item_computed = MenuItemModel(
            venue_id=venue_a.id,
            position=0,
            name="Computed Item",
            macro_status=MenuItemMacroStatus.COMPUTED,
        )
        menu_item_validated = MenuItemModel(
            venue_id=venue_a.id,
            position=1,
            name="Validated Item",
            macro_status=MenuItemMacroStatus.VALIDATED,
        )
        menu_item_failed = MenuItemModel(
            venue_id=venue_b.id,
            position=0,
            name="Failed Item",
            macro_status=MenuItemMacroStatus.FAILED,
        )
        session.add_all([menu_item_computed, menu_item_validated, menu_item_failed])
        await session.flush()

        session.add_all(
            [
                MenuSyncJobModel(
                    venue_id=venue_a.id,
                    status=MenuSyncStatus.SYNCED,
                    final_url="https://example.com/resolved-menu-a",
                    extracted_payload={"items": []},
                ),
                MenuSyncJobModel(
                    venue_id=venue_b.id,
                    status=MenuSyncStatus.PENDING,
                ),
                MenuSyncJobModel(
                    venue_id=venue_b.id,
                    status=MenuSyncStatus.FAILED,
                    failed_stage=MenuSyncFailedStage.EXTRACT,
                ),
            ]
        )

        session.add_all(
            [
                MacroSyncJobModel(
                    menu_item_id=menu_item_computed.id,
                    status=MacroSyncJobStatus.SYNCED,
                ),
                MacroSyncJobModel(
                    menu_item_id=menu_item_validated.id,
                    status=MacroSyncJobStatus.SYNCED,
                ),
                MacroSyncJobModel(
                    menu_item_id=menu_item_validated.id,
                    status=MacroSyncJobStatus.RESOLVED,
                ),
                MacroSyncJobModel(
                    menu_item_id=menu_item_failed.id,
                    status=MacroSyncJobStatus.FAILED,
                    failed_stage=MacroSyncFailedStage.SYNC,
                ),
            ]
        )

        session.add_all(
            [
                RunModel(
                    stage="dashboard:meal-recommendation",
                    attempt=1,
                    model="gemini-3-flash-preview",
                    feature="meal_recommendation",
                    status=RunStatus.SUCCESS,
                ),
                RunModel(
                    stage="dashboard:meal-recommendation:retry",
                    attempt=1,
                    model="gemini-3-flash-preview",
                    feature="meal_recommendation",
                    status=RunStatus.ERROR,
                ),
                RunModel(
                    stage="dashboard:macro-sync",
                    attempt=1,
                    model="gemini-3-flash-preview",
                    feature="macro_sync",
                    status=RunStatus.PENDING,
                ),
                RunModel(
                    stage="dashboard:macro-sync:retry",
                    attempt=1,
                    model="gemini-3-flash-preview",
                    feature="macro_sync",
                    status=RunStatus.SUCCESS,
                ),
            ]
        )
        await session.commit()

    response = await admin_test_client.get("/admin")
    assert response.status_code == 200
    body = response.text

    assert 'data-testid="kerly-dashboard"' in body
    assert "Unified platform health for admins" not in body

    assert _extract_kpi_value(body, "users") == "2"
    assert _extract_kpi_value(body, "venues") == "2"
    assert _extract_kpi_value(body, "menu-items") == "3"
    assert _extract_kpi_value(body, "llm-runs") == "4"
    assert "67% macro coverage" in body

    assert _extract_pipeline_success_rate(body, "menu-sync") == 33
    assert _extract_pipeline_success_rate(body, "macro-sync") == 50
    assert _extract_pipeline_success_rate(body, "llm-runs") == 50

    assert "meal_recommendation" in body
    assert "macro_sync" in body


async def test_admin_venue_detail_renders_menu_gallery(
    admin_test_client: AsyncTestClient[Litestar],
    db_sessionmaker,
) -> None:
    await _login_admin(admin_test_client, db_sessionmaker)

    async with db_sessionmaker() as session:
        venue = VenueModel(
            yelp_id="venue-gallery-test",
            name="Gallery Venue",
            category=VenueCategory.RESTAURANT,
            city="San Francisco",
            state="CA",
        )
        session.add(venue)
        await session.flush()

        session.add_all(
            [
                MenuItemModel(
                    venue_id=venue.id,
                    position=2,
                    name="Third Dish",
                    description=None,
                    image_url=None,
                    price=None,
                    categories=None,
                    macro_status=MenuItemMacroStatus.PENDING,
                ),
                MenuItemModel(
                    venue_id=venue.id,
                    position=0,
                    name="First Dish",
                    description="House favorite.",
                    image_url="https://example.com/images/first-dish.jpg",
                    price=Decimal("12.50"),
                    calories=510,
                    protein_g=Decimal("32.50"),
                    carbs_g=Decimal("44.00"),
                    fat_g=Decimal("18.00"),
                    categories=["Entree", "House"],
                    macro_status=MenuItemMacroStatus.FAILED,
                ),
                MenuItemModel(
                    venue_id=venue.id,
                    position=1,
                    name="Second Dish",
                    description="Zero values should render as values.",
                    image_url="mailto:menus@example.com",
                    price=Decimal("0.00"),
                    calories=0,
                    protein_g=Decimal("0.00"),
                    carbs_g=Decimal("0.00"),
                    fat_g=Decimal("0.00"),
                    categories=[],
                    macro_status=MenuItemMacroStatus.COMPUTED,
                ),
            ]
        )
        await session.commit()
        venue_id = venue.id

    response = await admin_test_client.get(f"/admin/venue/detail/{venue_id}")
    assert response.status_code == 200
    body = response.text

    assert "Menu Items" in body
    assert body.count('data-testid="menu-item-card"') == 3

    first_idx = body.index("First Dish")
    second_idx = body.index("Second Dish")
    third_idx = body.index("Third Dish")
    assert first_idx < second_idx < third_idx

    assert "$12.50" in body
    assert "$0.00" in body
    assert "0 kcal" in body
    assert "0.00 g" in body

    assert "Description not available." in body
    assert "Price unavailable" in body
    assert "No category" in body
    assert "Image unavailable" in body
    assert "/admin/statics/img/menu_item_placeholder.svg" in body

    assert "Open item detail" in body
    assert "Macro Status" not in body
    assert 'data-label="Position"' not in body
    assert "Venue Id" not in body
    assert "Confidence:" in body


async def test_admin_venue_detail_renders_empty_menu_state(
    admin_test_client: AsyncTestClient[Litestar],
    db_sessionmaker,
) -> None:
    await _login_admin(admin_test_client, db_sessionmaker)

    async with db_sessionmaker() as session:
        venue = VenueModel(
            yelp_id="venue-empty-menu-test",
            name="Venue Without Menu",
            category=VenueCategory.CAFE,
            city="San Francisco",
            state="CA",
        )
        session.add(venue)
        await session.commit()
        venue_id = venue.id

    response = await admin_test_client.get(f"/admin/venue/detail/{venue_id}")
    assert response.status_code == 200
    body = response.text

    assert "Menu Items" in body
    assert "No menu items available yet." in body
    assert body.count('data-testid="menu-item-card"') == 0


async def test_admin_venue_detail_filters_to_computed_macros(
    admin_test_client: AsyncTestClient[Litestar],
    db_sessionmaker,
) -> None:
    await _login_admin(admin_test_client, db_sessionmaker)

    async with db_sessionmaker() as session:
        venue = VenueModel(
            yelp_id="venue-computed-filter-test",
            name="Computed Filter Venue",
            category=VenueCategory.RESTAURANT,
            city="San Francisco",
            state="CA",
        )
        session.add(venue)
        await session.flush()

        session.add_all(
            [
                MenuItemModel(
                    venue_id=venue.id,
                    position=0,
                    name="Pending Dish",
                    macro_status=MenuItemMacroStatus.PENDING,
                ),
                MenuItemModel(
                    venue_id=venue.id,
                    position=1,
                    name="Computed Dish",
                    calories=420,
                    protein_g=Decimal("26.00"),
                    carbs_g=Decimal("38.00"),
                    fat_g=Decimal("18.00"),
                    macro_status=MenuItemMacroStatus.COMPUTED,
                ),
                MenuItemModel(
                    venue_id=venue.id,
                    position=2,
                    name="Validated Dish",
                    calories=400,
                    protein_g=Decimal("22.00"),
                    carbs_g=Decimal("35.00"),
                    fat_g=Decimal("16.00"),
                    macro_status=MenuItemMacroStatus.VALIDATED,
                ),
                MenuItemModel(
                    venue_id=venue.id,
                    position=3,
                    name="Failed Dish",
                    macro_status=MenuItemMacroStatus.FAILED,
                ),
            ]
        )
        await session.commit()
        venue_id = venue.id

    response = await admin_test_client.get(
        f"/admin/venue/detail/{venue_id}?macro_status=computed"
    )
    assert response.status_code == 200
    body = response.text

    assert "Computed Macros" in body
    assert body.count('data-testid="menu-item-card"') == 2
    assert "Computed Dish" in body
    assert "Validated Dish" in body
    assert "Pending Dish" not in body
    assert "Failed Dish" not in body


async def test_admin_venue_detail_shows_confidence_and_validation_toggle(
    admin_test_client: AsyncTestClient[Litestar],
    db_sessionmaker,
) -> None:
    await _login_admin(admin_test_client, db_sessionmaker)

    async with db_sessionmaker() as session:
        venue = VenueModel(
            yelp_id="venue-confidence-toggle-test",
            name="Confidence Toggle Venue",
            category=VenueCategory.RESTAURANT,
            city="San Francisco",
            state="CA",
        )
        session.add(venue)
        await session.flush()

        computed_item = MenuItemModel(
            venue_id=venue.id,
            position=0,
            name="Computed Item",
            calories=540,
            protein_g=Decimal("29.00"),
            carbs_g=Decimal("48.00"),
            fat_g=Decimal("21.00"),
            macro_status=MenuItemMacroStatus.COMPUTED,
        )
        validated_item = MenuItemModel(
            venue_id=venue.id,
            position=1,
            name="Validated Item",
            calories=510,
            protein_g=Decimal("25.00"),
            carbs_g=Decimal("44.00"),
            fat_g=Decimal("20.00"),
            macro_status=MenuItemMacroStatus.VALIDATED,
        )
        pending_item = MenuItemModel(
            venue_id=venue.id,
            position=2,
            name="Pending Item",
            macro_status=MenuItemMacroStatus.PENDING,
        )
        session.add_all([computed_item, validated_item, pending_item])
        await session.flush()

        session.add_all(
            [
                MacroSyncJobModel(
                    menu_item_id=computed_item.id,
                    status=MacroSyncJobStatus.RESOLVED,
                    payload={"confidence": 0.91},
                ),
                MacroSyncJobModel(
                    menu_item_id=validated_item.id,
                    status=MacroSyncJobStatus.RESOLVED,
                    payload={"confidence": 0.78},
                ),
            ]
        )
        await session.commit()
        venue_id = venue.id

    response = await admin_test_client.get(f"/admin/venue/detail/{venue_id}")
    assert response.status_code == 200
    body = response.text

    assert "Confidence:" in body
    assert "91%" in body
    assert "78%" in body
    assert "Mark as Validated" in body
    assert "Mark as Computed" in body
    assert body.count('data-toggle-macro-validation="true"') == 2


async def test_admin_macro_sync_job_list_includes_confidence_and_filters(
    admin_test_client: AsyncTestClient[Litestar],
    db_sessionmaker,
) -> None:
    await _login_admin(admin_test_client, db_sessionmaker)

    async with db_sessionmaker() as session:
        venue = VenueModel(
            yelp_id="macro-sync-confidence-venue",
            name="Confidence Venue",
            category=VenueCategory.RESTAURANT,
            city="San Francisco",
            state="CA",
        )
        session.add(venue)
        await session.flush()

        low_item = MenuItemModel(
            venue_id=venue.id,
            position=0,
            name="Low Confidence Item",
            macro_status=MenuItemMacroStatus.FAILED,
        )
        high_item = MenuItemModel(
            venue_id=venue.id,
            position=1,
            name="High Confidence Item",
            macro_status=MenuItemMacroStatus.FAILED,
        )
        session.add_all([low_item, high_item])
        await session.flush()

        low_job = MacroSyncJobModel(
            menu_item_id=low_item.id,
            status=MacroSyncJobStatus.RESOLVED,
            payload={"confidence": 0.35},
        )
        high_job = MacroSyncJobModel(
            menu_item_id=high_item.id,
            status=MacroSyncJobStatus.RESOLVED,
            payload={"confidence": 0.91},
        )
        session.add_all([low_job, high_job])
        await session.commit()
        high_job_id = high_job.id

    list_response = await admin_test_client.get("/admin/macro-sync-job/list")
    assert list_response.status_code == 200
    assert "Confidence" in list_response.text

    api_response = await admin_test_client.get(
        "/admin/api/macro-sync-job",
        params={"where": json.dumps({"confidence": {"ge": 0.8}})},
    )
    assert api_response.status_code == 200
    data = api_response.json()
    assert data["total"] == 1
    assert len(data["items"]) == 1
    assert int(data["items"][0]["id"]) == high_job_id


async def test_admin_menu_item_row_action_toggles_macro_validation(
    admin_test_client: AsyncTestClient[Litestar],
    db_sessionmaker,
) -> None:
    await _login_admin(admin_test_client, db_sessionmaker)

    async with db_sessionmaker() as session:
        venue = VenueModel(
            yelp_id="menu-item-toggle-validation-test",
            name="Menu Item Toggle Validation",
            category=VenueCategory.RESTAURANT,
            city="San Francisco",
            state="CA",
        )
        session.add(venue)
        await session.flush()

        menu_item = MenuItemModel(
            venue_id=venue.id,
            position=0,
            name="Toggle Item",
            calories=380,
            protein_g=Decimal("21.00"),
            carbs_g=Decimal("31.00"),
            fat_g=Decimal("14.00"),
            macro_status=MenuItemMacroStatus.COMPUTED,
        )
        session.add(menu_item)
        await session.commit()
        menu_item_id = menu_item.id

    response_1 = await admin_test_client.post(
        "/admin/api/menu-item/row-action",
        params={"pk": str(menu_item_id), "name": "toggle_macro_validation"},
    )
    assert response_1.status_code == 200
    assert response_1.json()["msg"] == "Menu item marked as validated."

    async with db_sessionmaker() as session:
        refreshed = await session.get(MenuItemModel, menu_item_id)
    assert refreshed is not None
    assert refreshed.macro_status == MenuItemMacroStatus.VALIDATED

    response_2 = await admin_test_client.post(
        "/admin/api/menu-item/row-action",
        params={"pk": str(menu_item_id), "name": "toggle_macro_validation"},
    )
    assert response_2.status_code == 200
    assert response_2.json()["msg"] == "Menu item marked as computed."

    async with db_sessionmaker() as session:
        refreshed_again = await session.get(MenuItemModel, menu_item_id)
    assert refreshed_again is not None
    assert refreshed_again.macro_status == MenuItemMacroStatus.COMPUTED


async def test_admin_run_list_includes_feature_and_filters(
    admin_test_client: AsyncTestClient[Litestar],
    db_sessionmaker,
) -> None:
    await _login_admin(admin_test_client, db_sessionmaker)

    async with db_sessionmaker() as session:
        run_with_feature = RunModel(
            stage="meal-recommendation:agent",
            attempt=1,
            model="gemini-3-flash-preview",
            feature="meal_recommendation",
            status=RunStatus.SUCCESS,
        )
        run_without_feature = RunModel(
            stage="macro-sync:macro-resolver",
            attempt=1,
            model="gemini-3-flash-preview",
            feature=None,
            status=RunStatus.SUCCESS,
        )
        session.add_all([run_with_feature, run_without_feature])
        await session.commit()
        run_with_feature_id = run_with_feature.id

    list_response = await admin_test_client.get("/admin/run/list")
    assert list_response.status_code == 200
    assert "Feature" in list_response.text

    api_response = await admin_test_client.get(
        "/admin/api/run",
        params={"where": json.dumps({"feature": {"eq": "meal_recommendation"}})},
    )
    assert api_response.status_code == 200
    payload = api_response.json()
    assert payload["total"] == 1
    assert len(payload["items"]) == 1
    assert int(payload["items"][0]["id"]) == run_with_feature_id
