from decimal import Decimal

import pytest
from sqlalchemy.exc import IntegrityError

from backend.apps.venues.models import MenuItemModel, VenueCategory, VenueModel


async def test_menu_item_model_create_and_get(db_sessionmaker) -> None:
    async with db_sessionmaker() as session:
        venue = VenueModel(
            yelp_id="yelp-venue-456",
            name="Example Cafe",
            category=VenueCategory.cafe,
        )
        session.add(venue)
        await session.flush()

        menu_item = MenuItemModel(
            venue=venue,
            position=1,
            name="Avocado Toast",
            description="Sourdough with avocado",
            image_url="https://example.com/menu/avocado-toast.jpg",
            price=Decimal("12.50"),
            calories=420,
            protein_g=Decimal("12.5"),
            carbs_g=Decimal("35.0"),
            fat_g=Decimal("18.0"),
            categories=["breakfast", "vegetarian"],
        )
        session.add(menu_item)
        await session.flush()
        assert menu_item.venue_id == venue.id
        assert menu_item.venue is venue
        await session.commit()
        menu_item_id = menu_item.id
        venue_id = venue.id

    async with db_sessionmaker() as session:
        fetched = await session.get(MenuItemModel, menu_item_id)

    assert fetched is not None
    assert fetched.id == menu_item_id
    assert fetched.venue_id == venue_id
    assert fetched.name == "Avocado Toast"
    assert fetched.price == Decimal("12.50")
    assert fetched.categories == ["breakfast", "vegetarian"]


async def test_menu_item_model_unique_position_per_venue(db_sessionmaker) -> None:
    async with db_sessionmaker() as session:
        venue = VenueModel(
            yelp_id="yelp-venue-457",
            name="Example Cafe",
            category=VenueCategory.cafe,
        )
        session.add(venue)
        await session.flush()

        session.add(
            MenuItemModel(
                venue=venue,
                position=1,
                name="Avocado Toast",
                description=None,
                image_url=None,
                price=Decimal("12.50"),
                calories=None,
                protein_g=None,
                carbs_g=None,
                fat_g=None,
                categories=None,
            )
        )
        await session.flush()

        session.add(
            MenuItemModel(
                venue=venue,
                position=1,
                name="Egg Toast",
                description=None,
                image_url=None,
                price=Decimal("10.00"),
                calories=None,
                protein_g=None,
                carbs_g=None,
                fat_g=None,
                categories=None,
            )
        )

        with pytest.raises(IntegrityError):
            await session.flush()
        await session.rollback()
