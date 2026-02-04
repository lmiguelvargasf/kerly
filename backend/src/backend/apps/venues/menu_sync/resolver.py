import datetime
from typing import Final

import httpx
from loguru import logger
from sqlalchemy.ext.asyncio import AsyncSession

from backend.ai import is_rate_limit_error
from backend.apps.venues.agents.menu_url_resolver.agent import MenuUrlResolverAgent
from backend.apps.venues.models import (
    MenuSyncFailedStage,
    MenuSyncJobModel,
    MenuSyncStatus,
    URLResolutionMethod,
    VenueModel,
)

MAX_URL_VALIDATION_ATTEMPTS: Final[int] = 3
DEFAULT_RESOLUTION_STAGE: Final[str] = "menu-sync:url-resolver"
DEFAULT_HTTP_TIMEOUT_SECONDS: Final[float] = 8.0


class MenuSyncJobNotFoundError(LookupError):
    def __init__(self, job_id: int) -> None:
        super().__init__(f"Menu sync job {job_id} not found.")


class VenueNotFoundError(LookupError):
    def __init__(self, venue_id: int) -> None:
        super().__init__(f"Venue {venue_id} not found for menu sync.")


async def resolve_menu_url_for_job(
    job_id: int,
    *,
    agent: MenuUrlResolverAgent | None = None,
    http_client: httpx.AsyncClient | None = None,
    session: AsyncSession,
    stage: str = DEFAULT_RESOLUTION_STAGE,
) -> MenuSyncJobModel:
    job = await session.get(MenuSyncJobModel, job_id)
    if job is None:
        raise MenuSyncJobNotFoundError(job_id)

    if job.status in {
        MenuSyncStatus.URL_RESOLVED,
        MenuSyncStatus.EXTRACTED,
        MenuSyncStatus.SYNCED,
    }:
        return job

    if job.status == MenuSyncStatus.FAILED and job.failed_stage not in {
        None,
        MenuSyncFailedStage.URL,
    }:
        return job

    if job.url_validation_attempts >= MAX_URL_VALIDATION_ATTEMPTS:
        logger.warning(
            "Menu sync job {} exceeded max URL validation attempts",
            job.id,
        )
        return job

    venue = await session.get(VenueModel, job.venue_id)
    if venue is None:
        job.status = MenuSyncStatus.FAILED
        job.failed_stage = MenuSyncFailedStage.URL
        job.error_message = "missing_venue"
        await session.commit()
        await session.refresh(job)
        raise VenueNotFoundError(job.venue_id)

    job.url_validation_attempts = (job.url_validation_attempts or 0) + 1
    attempt = job.url_validation_attempts
    job.failed_stage = None
    job.error_message = None

    resolved = False
    http_timeout = httpx.Timeout(DEFAULT_HTTP_TIMEOUT_SECONDS)

    async def run_with_client(client: httpx.AsyncClient) -> None:
        nonlocal resolved
        resolver = agent or MenuUrlResolverAgent(http_client=client)
        result = None
        try:
            async with resolver.track_run(
                session=session,
                job=job,
                stage=stage,
                attempt=attempt,
            ) as run:
                result = await resolver.resolve(venue)

            if run is not None:
                run.input_json = {
                    **(run.input_json or {}),
                    "venue_id": venue.id,
                    "job_id": job.id,
                }
                run.output_json = {
                    **(run.output_json or {}),
                    "menu_url": result.menu_url if result else None,
                    "thought_process": result.thought_process if result else None,
                }
        except Exception as exc:  # noqa: BLE001
            if is_rate_limit_error(exc):
                job.status = MenuSyncStatus.FAILED
                job.failed_stage = MenuSyncFailedStage.URL
                job.error_message = "url_resolution_rate_limited"
            else:
                job.status = MenuSyncStatus.FAILED
                job.failed_stage = MenuSyncFailedStage.URL
                job.error_message = f"url_resolution_error:{exc.__class__.__name__}"
            logger.exception(
                "Menu sync job {} URL resolution failed",
                job.id,
            )
            return

        if result and result.menu_url:
            job.final_url = result.menu_url
            job.url_resolution_method = URLResolutionMethod.SEARCH
            job.status = MenuSyncStatus.URL_RESOLVED
            job.url_validated_at = datetime.datetime.now(datetime.UTC)
            job.failed_stage = None
            job.error_message = None
            resolved = True
            logger.info(
                "Menu sync job {} resolved URL via search: {}",
                job.id,
                result.menu_url,
            )
        else:
            job.status = MenuSyncStatus.NO_URL_FOUND
            job.final_url = None
            job.url_resolution_method = None
            job.url_validated_at = None
            job.failed_stage = None
            job.error_message = None
            logger.info(
                "Menu sync job {} found no URL via search",
                job.id,
            )

    try:
        if http_client is None:
            async with httpx.AsyncClient(
                timeout=http_timeout,
                follow_redirects=True,
            ) as client:
                await run_with_client(client)
        else:
            await run_with_client(http_client)
    except Exception as exc:  # noqa: BLE001
        if is_rate_limit_error(exc):
            job.status = MenuSyncStatus.FAILED
            job.failed_stage = MenuSyncFailedStage.URL
            job.error_message = "url_resolution_rate_limited"
        else:
            job.status = MenuSyncStatus.FAILED
            job.failed_stage = MenuSyncFailedStage.URL
            job.error_message = f"url_resolution_error:{exc.__class__.__name__}"
        logger.exception(
            "Menu sync job {} URL resolution unexpected failure",
            job.id,
        )

    if not resolved and job.status not in {
        MenuSyncStatus.NO_URL_FOUND,
        MenuSyncStatus.FAILED,
    }:
        job.status = MenuSyncStatus.NO_URL_FOUND
        job.final_url = None
        job.url_resolution_method = None
        job.url_validated_at = None
        job.failed_stage = None
        job.error_message = None

    await session.commit()
    await session.refresh(job)
    return job
