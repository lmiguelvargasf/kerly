import datetime

import pytest
from sqlalchemy.exc import IntegrityError

from backend.apps.meals.models import (
    MacroSyncFailedStage,
    MacroSyncJobModel,
    MacroSyncJobStatus,
)
from backend.apps.venues.models import MenuItemModel, VenueCategory, VenueModel


@pytest.fixture
async def menu_item_id(db_sessionmaker) -> int:
    async with db_sessionmaker() as session:
        venue = VenueModel(
            yelp_id="yelp-macro-sync-venue",
            name="Macro Sync Test Venue",
            category=VenueCategory.RESTAURANT,
        )
        session.add(venue)
        await session.flush()

        menu_item = MenuItemModel(
            venue=venue,
            position=1,
            name="Chicken Wrap",
        )
        session.add(menu_item)
        await session.commit()
        return menu_item.id


async def test_macro_sync_job_defaults(
    db_sessionmaker,
    menu_item_id,
) -> None:
    async with db_sessionmaker() as session:
        job = MacroSyncJobModel(menu_item_id=menu_item_id)
        session.add(job)
        await session.commit()
        job_id = job.id

    async with db_sessionmaker() as session:
        fetched = await session.get(MacroSyncJobModel, job_id)

    assert fetched is not None
    assert fetched.menu_item_id == menu_item_id
    assert fetched.status == MacroSyncJobStatus.PENDING
    assert fetched.synced_attempts == 0
    assert fetched.payload is None
    assert fetched.error_message is None
    assert fetched.synced_at is None
    assert fetched.last_error is None


async def test_macro_sync_job_rejects_missing_menu_item(db_sessionmaker) -> None:
    async with db_sessionmaker() as session:
        job = MacroSyncJobModel(menu_item_id=999_999_999)
        session.add(job)
        with pytest.raises(IntegrityError):
            await session.commit()
        await session.rollback()


async def test_macro_sync_job_synced_row_persists(
    db_sessionmaker,
    menu_item_id,
) -> None:
    synced_at = datetime.datetime.now(datetime.UTC)
    payload = {
        "calories": 640,
        "protein_g": 32.0,
        "carbs_g": 58.0,
        "fat_g": 24.0,
    }

    async with db_sessionmaker() as session:
        job = MacroSyncJobModel(
            menu_item_id=menu_item_id,
            status=MacroSyncJobStatus.SYNCED,
            synced_attempts=1,
            payload=payload,
            synced_at=synced_at,
        )
        session.add(job)
        await session.commit()
        job_id = job.id

    async with db_sessionmaker() as session:
        fetched = await session.get(MacroSyncJobModel, job_id)

    assert fetched is not None
    assert fetched.status == MacroSyncJobStatus.SYNCED
    assert fetched.synced_attempts == 1
    assert fetched.payload == payload
    assert fetched.synced_at == synced_at


async def test_macro_sync_job_resolved_state_persists(
    db_sessionmaker,
    menu_item_id,
) -> None:
    payload = {
        "calories": 640,
        "protein_g": 32.0,
        "carbs_g": 58.0,
        "fat_g": 24.0,
        "confidence": 0.81,
    }

    async with db_sessionmaker() as session:
        job = MacroSyncJobModel(
            menu_item_id=menu_item_id,
            status=MacroSyncJobStatus.RESOLVED,
            synced_attempts=1,
            payload=payload,
        )
        session.add(job)
        await session.commit()
        job_id = job.id

    async with db_sessionmaker() as session:
        fetched = await session.get(MacroSyncJobModel, job_id)

    assert fetched is not None
    assert fetched.status == MacroSyncJobStatus.RESOLVED
    assert fetched.payload == payload
    assert fetched.synced_at is None


async def test_macro_sync_job_failed_state_persists(
    db_sessionmaker,
    menu_item_id,
) -> None:
    async with db_sessionmaker() as session:
        job = MacroSyncJobModel(
            menu_item_id=menu_item_id,
            status=MacroSyncJobStatus.FAILED,
            failed_stage=MacroSyncFailedStage.SYNC,
            synced_attempts=2,
            error_message="Upsert failed on menu item update",
            last_error="sync_failed:integrity_error",
        )
        session.add(job)
        await session.commit()
        job_id = job.id

    async with db_sessionmaker() as session:
        fetched = await session.get(MacroSyncJobModel, job_id)

    assert fetched is not None
    assert fetched.status == MacroSyncJobStatus.FAILED
    assert fetched.failed_stage == MacroSyncFailedStage.SYNC
    assert fetched.synced_attempts == 2
    assert fetched.error_message == "Upsert failed on menu item update"
    assert fetched.last_error == "sync_failed:integrity_error"


async def test_macro_sync_job_failed_stage_consistency(
    db_sessionmaker,
    menu_item_id,
) -> None:
    async with db_sessionmaker() as session:
        failed_without_stage = MacroSyncJobModel(
            menu_item_id=menu_item_id,
            status=MacroSyncJobStatus.FAILED,
            failed_stage=None,
        )
        session.add(failed_without_stage)
        with pytest.raises(IntegrityError):
            await session.commit()
        await session.rollback()

    async with db_sessionmaker() as session:
        pending_with_stage = MacroSyncJobModel(
            menu_item_id=menu_item_id,
            status=MacroSyncJobStatus.PENDING,
            failed_stage=MacroSyncFailedStage.RESOLVE,
        )
        session.add(pending_with_stage)
        with pytest.raises(IntegrityError):
            await session.commit()
        await session.rollback()


async def test_start_sync_attempt_transitions_failed_resolve_to_pending(
    db_sessionmaker,
    menu_item_id,
) -> None:
    async with db_sessionmaker() as session:
        job = MacroSyncJobModel(
            menu_item_id=menu_item_id,
            status=MacroSyncJobStatus.FAILED,
            failed_stage=MacroSyncFailedStage.RESOLVE,
            synced_attempts=1,
            error_message="resolve_error:timeout",
            last_error="resolve_error:timeout",
        )
        session.add(job)
        await session.commit()
        job_id = job.id

    async with db_sessionmaker() as session:
        fetched = await session.get(MacroSyncJobModel, job_id)
        assert fetched is not None

        attempt = fetched.start_sync_attempt()
        await session.commit()
        await session.refresh(fetched)

    assert attempt == 2
    assert fetched.status == MacroSyncJobStatus.PENDING
    assert fetched.failed_stage is None
    assert fetched.error_message is None
    assert fetched.last_error is None
    assert fetched.synced_attempts == 2


async def test_start_sync_attempt_transitions_failed_sync_to_resolved(
    db_sessionmaker,
    menu_item_id,
) -> None:
    payload = {
        "calories": 420,
        "protein_g": 24.0,
        "carbs_g": 41.0,
        "fat_g": 11.0,
        "confidence": 0.72,
    }

    async with db_sessionmaker() as session:
        job = MacroSyncJobModel(
            menu_item_id=menu_item_id,
            status=MacroSyncJobStatus.FAILED,
            failed_stage=MacroSyncFailedStage.SYNC,
            synced_attempts=1,
            payload=payload,
            error_message="low_confidence",
            last_error="low_confidence",
        )
        session.add(job)
        await session.commit()
        job_id = job.id

    async with db_sessionmaker() as session:
        fetched = await session.get(MacroSyncJobModel, job_id)
        assert fetched is not None

        attempt = fetched.start_sync_attempt()
        await session.commit()
        await session.refresh(fetched)

    assert attempt == 2
    assert fetched.status == MacroSyncJobStatus.RESOLVED
    assert fetched.failed_stage is None
    assert fetched.error_message is None
    assert fetched.last_error is None
    assert fetched.synced_attempts == 2
    assert fetched.payload == payload
