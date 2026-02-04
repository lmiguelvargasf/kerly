import httpx
from loguru import logger
from sqlalchemy.ext.asyncio import AsyncSession

from backend.apps.venues.models import (
    MenuSyncFailedStage,
    MenuSyncJobModel,
    MenuSyncStatus,
)

from .extractor import extract_menu_for_job
from .persist import sync_menu_items_for_job
from .resolver import DEFAULT_HTTP_TIMEOUT_SECONDS, resolve_menu_url_for_job


async def create_menu_sync_job(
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


async def run_menu_sync_job(
    job_id: int,
    *,
    session: AsyncSession,
) -> MenuSyncJobModel:
    async with httpx.AsyncClient(
        timeout=httpx.Timeout(DEFAULT_HTTP_TIMEOUT_SECONDS),
        follow_redirects=True,
    ) as http_client:
        job = await resolve_menu_url_for_job(
            job_id,
            http_client=http_client,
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
    session: AsyncSession,
) -> MenuSyncJobModel:
    job = await create_menu_sync_job(venue_id, session=session)
    return await run_menu_sync_job(
        job.id,
        session=session,
    )
