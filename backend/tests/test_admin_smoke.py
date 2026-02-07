import json
from collections.abc import AsyncIterator
from decimal import Decimal

import pytest
from argon2 import PasswordHasher
from litestar import Litestar
from litestar.testing import AsyncTestClient
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from backend.application import create_app
from backend.apps.meals.models import MacroSyncJobModel, MacroSyncJobStatus
from backend.apps.users.models import UserModel
from backend.apps.venues.models import (
    MenuItemMacroStatus,
    MenuItemModel,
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


async def test_admin_login_success(
    admin_test_client: AsyncTestClient[Litestar],
    db_sessionmaker,
) -> None:
    await _login_admin(admin_test_client, db_sessionmaker)

    response = await admin_test_client.get("/admin")
    assert response.status_code == 200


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
    assert ">failed<" not in body.lower()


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
    assert body.count('data-testid="menu-item-card"') == 1
    assert "Computed Dish" in body
    assert "Pending Dish" not in body
    assert "Failed Dish" not in body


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
