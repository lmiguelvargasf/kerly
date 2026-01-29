from sqlalchemy import select
from sqlalchemy.orm import selectinload

from backend.apps.venues.models import (
    MenuIngestionJobModel,
    MenuIngestionJobStatus,
    VenueCategory,
    VenueModel,
)


async def test_menu_ingestion_job_defaults(db_sessionmaker) -> None:
    async with db_sessionmaker() as session:
        venue = VenueModel(
            yelp_id="yelp-venue-201",
            name="Example Bistro",
            category=VenueCategory.RESTAURANT,
            menu_url="https://example.com/menu",
        )
        session.add(venue)
        await session.commit()
        venue_id = venue.id

    async with db_sessionmaker() as session:
        job = MenuIngestionJobModel(
            venue_id=venue_id, menu_url="https://example.com/menu"
        )
        session.add(job)
        await session.commit()
        job_id = job.id

    async with db_sessionmaker() as session:
        fetched = await session.get(MenuIngestionJobModel, job_id)

    assert fetched is not None
    assert fetched.id == job_id
    assert fetched.venue_id == venue_id
    assert fetched.menu_url == "https://example.com/menu"
    assert fetched.status == MenuIngestionJobStatus.PENDING
    assert fetched.fetch_attempts == 0
    assert fetched.extract_attempts == 0
    assert fetched.final_url is None
    assert fetched.http_status is None
    assert fetched.content_type_detected is None
    assert fetched.content_bytes is None
    assert fetched.content_blob is None
    assert fetched.content_sha256 is None
    assert fetched.fetched_at is None
    assert fetched.last_error is None


async def test_menu_ingestion_job_relationship(db_sessionmaker) -> None:
    async with db_sessionmaker() as session:
        venue = VenueModel(
            yelp_id="yelp-venue-202",
            name="Corner Deli",
            category=VenueCategory.RESTAURANT,
        )
        session.add(venue)
        await session.commit()
        job = MenuIngestionJobModel(
            venue_id=venue.id, menu_url="https://example.com/menu2"
        )
        session.add(job)
        await session.commit()
        job_id = job.id
        venue_id = venue.id

    async with db_sessionmaker() as session:
        fetched_venue = await session.scalar(
            select(VenueModel)
            .options(selectinload(VenueModel.menu_ingestion_jobs))
            .where(VenueModel.id == venue_id)
        )
        fetched_job = await session.scalar(
            select(MenuIngestionJobModel)
            .options(selectinload(MenuIngestionJobModel.venue))
            .where(MenuIngestionJobModel.id == job_id)
        )

    assert fetched_venue is not None
    assert fetched_job is not None
    assert fetched_job in fetched_venue.menu_ingestion_jobs
    assert fetched_job.venue is fetched_venue
