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


async def create_menu_sync_job(
    venue_id: int,
    *,
    session: AsyncSession | None = None,
) -> MenuSyncJobModel:
    async with get_session(session) as db_session:
        job = MenuSyncJobModel(venue_id=venue_id)
        db_session.add(job)
        await db_session.commit()
        await db_session.refresh(job)
        logger.info("Created menu sync job {} for venue {}", job.id, venue_id)
        return job


async def run_menu_sync_job(
    job_id: int,
    *,
    preferred_url: str | None = None,
    session: AsyncSession | None = None,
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


async def run_menu_sync_for_venue(
    venue_id: int,
    *,
    preferred_url: str | None = None,
    session: AsyncSession | None = None,
) -> MenuSyncJobModel:
    job = await create_menu_sync_job(venue_id, session=session)
    return await run_menu_sync_job(
        job.id,
        preferred_url=preferred_url,
        session=session,
    )
