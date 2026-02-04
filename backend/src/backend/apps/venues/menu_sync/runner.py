from loguru import logger
from sqlalchemy.ext.asyncio import AsyncSession

from backend.apps.venues.models import (
    MenuSyncFailedStage,
    MenuSyncJobModel,
    MenuSyncStatus,
)
from backend.db.session import get_session

from .extractor import extract_menu_for_job
from .persist import sync_menu_items_for_job
from .resolver import resolve_menu_url_for_job


class MenuSyncJobNotFoundError(LookupError):
    def __init__(self, job_id: int) -> None:
        super().__init__(f"Menu sync job {job_id} not found.")


async def _create_menu_sync_job_with_session(
    venue_id: int,
    *,
    session: AsyncSession,
) -> MenuSyncJobModel:
    job = MenuSyncJobModel(venue_id=venue_id)
    session.add(job)
    await session.commit()
    await session.refresh(job)
    logger.info("Created menu sync job {} for venue {}", job.id, venue_id)
    return job


async def create_menu_sync_job(
    venue_id: int,
    *,
    session: AsyncSession | None = None,
) -> MenuSyncJobModel:
    async with get_session(session) as db_session:
        return await _create_menu_sync_job_with_session(
            venue_id,
            session=db_session,
        )


async def _run_menu_sync_job_with_session(
    job_id: int,
    *,
    preferred_url: str | None,
    session: AsyncSession,
) -> MenuSyncJobModel:
    job = await resolve_menu_url_for_job(
        job_id,
        preferred_url=preferred_url,
        session=session,
    )

    if job.status in {MenuSyncStatus.NO_URL_FOUND}:
        return job
    if (
        job.status == MenuSyncStatus.FAILED
        and job.failed_stage == MenuSyncFailedStage.URL
    ):
        return job

    job = await extract_menu_for_job(job_id, session=session)

    if (
        job.status == MenuSyncStatus.FAILED
        and job.failed_stage == MenuSyncFailedStage.EXTRACT
    ):
        return job

    return await sync_menu_items_for_job(job_id, session=session)


async def run_menu_sync_job(
    job_id: int,
    *,
    preferred_url: str | None = None,
    session: AsyncSession | None = None,
) -> MenuSyncJobModel:
    async with get_session(session) as db_session:
        return await _run_menu_sync_job_with_session(
            job_id,
            preferred_url=preferred_url,
            session=db_session,
        )


async def run_menu_sync_for_venue(
    venue_id: int,
    *,
    preferred_url: str | None = None,
    session: AsyncSession | None = None,
) -> MenuSyncJobModel:
    async with get_session(session) as db_session:
        job = await _create_menu_sync_job_with_session(
            venue_id,
            session=db_session,
        )
        return await _run_menu_sync_job_with_session(
            job.id,
            preferred_url=preferred_url,
            session=db_session,
        )
