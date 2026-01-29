from decimal import Decimal

from sqlalchemy import select

from backend.apps.venues.menu_ingestion.persist import persist_menu_items
from backend.apps.venues.models import (
    MenuIngestionJobModel,
    MenuIngestionJobStatus,
    MenuItemModel,
    VenueCategory,
    VenueModel,
)


async def test_persist_menu_items_idempotent(db_sessionmaker) -> None:
    async with db_sessionmaker() as session:
        venue = VenueModel(
            yelp_id="yelp-venue-301",
            name="Sample Grill",
            category=VenueCategory.restaurant,
        )
        session.add(venue)
        await session.commit()
        venue_id = venue.id

    extracted_payload = {
        "items": [
            {
                "position": 0,
                "name": "Burger",
                "description": None,
                "image_url": None,
                "price": "12.00",
                "calories": None,
                "protein_g": None,
                "carbs_g": None,
                "fat_g": None,
                "categories": ["entrees"],
            },
            {
                "position": 1,
                "name": "Burger",
                "description": "Juicy",
                "image_url": None,
                "price": "12.00",
                "calories": None,
                "protein_g": None,
                "carbs_g": None,
                "fat_g": None,
                "categories": None,
            },
            {
                "position": 2,
                "name": "Water",
                "description": None,
                "image_url": None,
                "price": "0.00",
                "calories": None,
                "protein_g": None,
                "carbs_g": None,
                "fat_g": None,
                "categories": None,
            },
            {
                "position": 3,
                "name": "Water",
                "description": None,
                "image_url": None,
                "price": None,
                "calories": None,
                "protein_g": None,
                "carbs_g": None,
                "fat_g": None,
                "categories": None,
            },
        ],
        "warnings": [],
        "confidence": 0.7,
    }

    async with db_sessionmaker() as session:
        job = MenuIngestionJobModel(
            venue_id=venue_id,
            menu_url="https://example.com/menu",
            status=MenuIngestionJobStatus.extracted,
            extracted_payload=extracted_payload,
        )
        session.add(job)
        await session.commit()
        job_id = job.id

    async with db_sessionmaker() as session:
        await persist_menu_items(job_id, session)

    async with db_sessionmaker() as session:
        items = (
            await session.scalars(
                select(MenuItemModel).where(MenuItemModel.venue_id == venue_id)
            )
        ).all()
        job = await session.get(MenuIngestionJobModel, job_id)

    assert job is not None
    assert job.status == MenuIngestionJobStatus.done
    assert job.persist_summary == {
        "items_total": 4,
        "items_created": 3,
        "items_updated": 0,
        "items_skipped": 0,
        "deduped_within_payload": 1,
        "warnings": [],
        "confidence": 0.7,
        "errors": [],
    }
    assert len(items) == 3
    assert items[0].name == "Burger"
    assert items[0].description == "Juicy"
    assert items[0].price == Decimal("12.00")
    assert items[0].categories == ["entrees"]
    assert {item.position for item in items if item.name == "Water"} == {2, 3}

    async with db_sessionmaker() as session:
        job = MenuIngestionJobModel(
            venue_id=venue_id,
            menu_url="https://example.com/menu",
            status=MenuIngestionJobStatus.extracted,
            extracted_payload=extracted_payload,
        )
        session.add(job)
        await session.commit()
        second_job_id = job.id

    async with db_sessionmaker() as session:
        await persist_menu_items(second_job_id, session)

    async with db_sessionmaker() as session:
        items = (
            await session.scalars(
                select(MenuItemModel).where(MenuItemModel.venue_id == venue_id)
            )
        ).all()
        second_job = await session.get(MenuIngestionJobModel, second_job_id)

    assert second_job is not None
    assert second_job.status == MenuIngestionJobStatus.done
    assert second_job.persist_summary["items_created"] == 0
    assert second_job.persist_summary["items_updated"] == 0
    assert second_job.persist_summary["items_skipped"] == 3
    assert len(items) == 3


async def test_persist_menu_items_updates_by_position(db_sessionmaker) -> None:
    async with db_sessionmaker() as session:
        venue = VenueModel(
            yelp_id="yelp-venue-302",
            name="Sample Grill",
            category=VenueCategory.restaurant,
        )
        session.add(venue)
        await session.commit()
        venue_id = venue.id

    async with db_sessionmaker() as session:
        session.add(
            MenuItemModel(
                venue_id=venue_id,
                position=0,
                name="Burger",
                description=None,
                image_url=None,
                price=None,
                calories=None,
                protein_g=None,
                carbs_g=None,
                fat_g=None,
                categories=None,
            )
        )
        await session.commit()

    extracted_payload = {
        "items": [
            {
                "position": 0,
                "name": "Burger",
                "description": "Juicy",
                "image_url": None,
                "price": "12.00",
                "calories": 350,
                "protein_g": 20.0,
                "carbs_g": 30.0,
                "fat_g": 15.0,
                "categories": ["entrees"],
            }
        ],
        "warnings": [],
        "confidence": 0.8,
    }

    async with db_sessionmaker() as session:
        job = MenuIngestionJobModel(
            venue_id=venue_id,
            menu_url="https://example.com/menu",
            status=MenuIngestionJobStatus.extracted,
            extracted_payload=extracted_payload,
        )
        session.add(job)
        await session.commit()
        job_id = job.id

    async with db_sessionmaker() as session:
        await persist_menu_items(job_id, session)

    async with db_sessionmaker() as session:
        items = (
            await session.scalars(
                select(MenuItemModel).where(MenuItemModel.venue_id == venue_id)
            )
        ).all()
        job = await session.get(MenuIngestionJobModel, job_id)

    assert job is not None
    assert job.status == MenuIngestionJobStatus.done
    assert len(items) == 1
    assert items[0].position == 0
    assert items[0].description == "Juicy"
    assert items[0].price == Decimal("12.00")
    assert items[0].calories == 350
    assert items[0].protein_g == Decimal("20.0")
    assert items[0].carbs_g == Decimal("30.0")
    assert items[0].fat_g == Decimal("15.0")
    assert items[0].categories == ["entrees"]
