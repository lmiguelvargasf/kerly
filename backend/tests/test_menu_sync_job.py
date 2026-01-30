import pytest
from sqlalchemy.exc import IntegrityError

from backend.apps.venues.models import (
    MenuSyncFailedStage,
    MenuSyncJobModel,
    MenuSyncStatus,
    URLResolutionMethod,
    VenueCategory,
    VenueModel,
)


@pytest.fixture
async def venue_id(db_sessionmaker) -> int:
    async with db_sessionmaker() as session:
        venue = VenueModel(
            yelp_id="yelp-menu-sync-venue",
            name="Menu Sync Test Venue",
            category=VenueCategory.RESTAURANT,
        )
        session.add(venue)
        await session.commit()
        return venue.id


async def test_menu_sync_job_attempts_must_be_non_negative(
    db_sessionmaker,
    venue_id,
) -> None:
    async with db_sessionmaker() as session:
        job = MenuSyncJobModel(
            venue_id=venue_id,
            url_validation_attempts=-1,
        )
        session.add(job)
        with pytest.raises(IntegrityError):
            await session.commit()
        await session.rollback()

    async with db_sessionmaker() as session:
        job = MenuSyncJobModel(
            venue_id=venue_id,
            extraction_attempts=-1,
        )
        session.add(job)
        with pytest.raises(IntegrityError):
            await session.commit()
        await session.rollback()


async def test_menu_sync_job_failed_stage_consistency(
    db_sessionmaker,
    venue_id,
) -> None:
    async with db_sessionmaker() as session:
        job = MenuSyncJobModel(
            venue_id=venue_id,
            status=MenuSyncStatus.FAILED,
            failed_stage=None,
        )
        session.add(job)
        with pytest.raises(IntegrityError):
            await session.commit()
        await session.rollback()

    async with db_sessionmaker() as session:
        job = MenuSyncJobModel(
            venue_id=venue_id,
            status=MenuSyncStatus.PENDING,
            failed_stage=MenuSyncFailedStage.URL,
        )
        session.add(job)
        with pytest.raises(IntegrityError):
            await session.commit()
        await session.rollback()


async def test_menu_sync_job_requires_final_url_when_validated_or_later(
    db_sessionmaker,
    venue_id,
) -> None:
    async with db_sessionmaker() as session:
        job = MenuSyncJobModel(
            venue_id=venue_id,
            status=MenuSyncStatus.URL_RESOLVED,
            final_url=None,
        )
        session.add(job)
        with pytest.raises(IntegrityError):
            await session.commit()
        await session.rollback()


async def test_menu_sync_job_no_url_found_has_no_final_url(
    db_sessionmaker,
    venue_id,
) -> None:
    async with db_sessionmaker() as session:
        job = MenuSyncJobModel(
            venue_id=venue_id,
            status=MenuSyncStatus.NO_URL_FOUND,
            final_url="https://example.com/menu",
            url_resolution_method=URLResolutionMethod.SEARCH,
        )
        session.add(job)
        with pytest.raises(IntegrityError):
            await session.commit()
        await session.rollback()


async def test_menu_sync_job_requires_payload_when_extracted(
    db_sessionmaker,
    venue_id,
) -> None:
    async with db_sessionmaker() as session:
        job = MenuSyncJobModel(
            venue_id=venue_id,
            status=MenuSyncStatus.EXTRACTED,
            final_url="https://example.com/menu",
            url_resolution_method=URLResolutionMethod.MANUAL,
            extracted_payload=None,
        )
        session.add(job)
        with pytest.raises(IntegrityError):
            await session.commit()
        await session.rollback()


async def test_menu_sync_job_final_url_requires_resolution_method(
    db_sessionmaker,
    venue_id,
) -> None:
    async with db_sessionmaker() as session:
        job = MenuSyncJobModel(
            venue_id=venue_id,
            final_url="https://example.com/menu",
            url_resolution_method=None,
        )
        session.add(job)
        with pytest.raises(IntegrityError):
            await session.commit()
        await session.rollback()


async def test_menu_sync_job_valid_row_persists(
    db_sessionmaker,
    venue_id,
) -> None:
    async with db_sessionmaker() as session:
        job = MenuSyncJobModel(
            venue_id=venue_id,
            status=MenuSyncStatus.EXTRACTED,
            original_url="https://example.com/original-menu",
            final_url="https://example.com/menu",
            url_resolution_method=URLResolutionMethod.SEARCH,
            extracted_payload={"items": []},
        )
        session.add(job)
        await session.commit()
        job_id = job.id

    async with db_sessionmaker() as session:
        fetched = await session.get(MenuSyncJobModel, job_id)

    assert fetched is not None
    assert fetched.id == job_id
    assert fetched.status == MenuSyncStatus.EXTRACTED
    assert fetched.final_url == "https://example.com/menu"
    assert fetched.extracted_payload == {"items": []}
