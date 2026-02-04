from dataclasses import dataclass
from typing import Final

import httpx
from loguru import logger
from sqlalchemy.ext.asyncio import AsyncSession

from backend.apps.venues.agents.menu_extractor.agent import MenuExtractorAgent
from backend.apps.venues.agents.menu_url_resolver.agent import MenuUrlResolverAgent
from backend.apps.venues.models import (
    MenuSyncJobModel,
    MenuSyncStatus,
)

from .extractor import extract_menu_for_job
from .persist import sync_menu_items_for_job
from .resolver import resolve_menu_url_for_job

DEFAULT_HTTP_TIMEOUT_SECONDS: Final[float] = 8.0


@dataclass(frozen=True)
class MenuSyncRunResult:
    job: MenuSyncJobModel
    url_resolved: bool
    extracted: bool
    synced: bool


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
) -> MenuSyncRunResult:
    async with httpx.AsyncClient(
        timeout=httpx.Timeout(DEFAULT_HTTP_TIMEOUT_SECONDS),
        follow_redirects=True,
    ) as http_client:
        agent = MenuUrlResolverAgent(http_client=http_client)
        job = await resolve_menu_url_for_job(
            job_id,
            agent=agent,
            session=session,
        )

    url_resolved = job.is_url_resolved_or_later
    if job.is_url_resolution_terminal:
        return MenuSyncRunResult(
            job=job,
            url_resolved=url_resolved,
            extracted=False,
            synced=False,
        )

    extractor_agent = MenuExtractorAgent()
    job = await extract_menu_for_job(
        job_id,
        agent=extractor_agent,
        session=session,
    )

    extracted = job.is_extracted_or_synced
    if job.is_failed_for_extract_stage:
        return MenuSyncRunResult(
            job=job,
            url_resolved=url_resolved,
            extracted=extracted,
            synced=False,
        )

    job = await sync_menu_items_for_job(job_id, session=session)
    synced = job.status == MenuSyncStatus.SYNCED
    return MenuSyncRunResult(
        job=job,
        url_resolved=url_resolved,
        extracted=extracted,
        synced=synced,
    )


async def run_menu_sync_for_venue(
    venue_id: int,
    *,
    session: AsyncSession,
) -> MenuSyncRunResult:
    job = await create_menu_sync_job(venue_id, session=session)
    return await run_menu_sync_job(job.id, session=session)
