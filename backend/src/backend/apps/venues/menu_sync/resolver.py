from typing import Final

from loguru import logger
from sqlalchemy.ext.asyncio import AsyncSession

from backend.ai import is_rate_limit_error
from backend.apps.venues.agents.menu_url_resolver.agent import MenuUrlResolverAgent
from backend.apps.venues.errors import MenuSyncJobNotFoundError, VenueNotFoundError
from backend.apps.venues.models import (
    MenuSyncFailedStage,
    MenuSyncJobModel,
    VenueModel,
)

from .utils import commit_and_refresh

MAX_URL_VALIDATION_ATTEMPTS: Final[int] = 3
DEFAULT_RESOLUTION_STAGE: Final[str] = "menu-sync:url-resolver"


async def resolve_menu_url_for_job(
    job_id: int,
    *,
    agent: MenuUrlResolverAgent,
    session: AsyncSession,
    stage: str = DEFAULT_RESOLUTION_STAGE,
) -> MenuSyncJobModel:
    job = await session.get(MenuSyncJobModel, job_id)
    if job is None:
        raise MenuSyncJobNotFoundError(job_id)

    if job.is_url_resolved_or_later:
        return job

    if job.is_failed_for_non_url_stage:
        return job

    venue = await session.get(VenueModel, job.venue_id)
    if venue is None:
        job.mark_failed(MenuSyncFailedStage.URL, "missing_venue")
        await commit_and_refresh(session, job)
        raise VenueNotFoundError(job.venue_id)

    if venue.menu_url:
        job.mark_url_resolved(venue.menu_url)
        logger.info(
            "Menu sync job {} using manual menu URL {}",
            job.id,
            venue.menu_url,
        )
        return await commit_and_refresh(session, job)

    if venue.resolved_menu_url:
        job.mark_url_resolved(venue.resolved_menu_url)
        logger.info(
            "Menu sync job {} using stored resolved menu URL {}",
            job.id,
            venue.resolved_menu_url,
        )
        return await commit_and_refresh(session, job)

    if job.url_validation_attempts >= MAX_URL_VALIDATION_ATTEMPTS:
        logger.warning(
            "Menu sync job {} exceeded max URL validation attempts",
            job.id,
        )
        return job

    attempt = job.start_url_validation_attempt()

    resolved = False

    async def run_resolution() -> None:
        nonlocal resolved
        result = None
        try:
            async with agent.track_run(
                session=session,
                job=job,
                stage=stage,
                attempt=attempt,
            ) as run:
                result = await agent.resolve(venue)
                run.merge_io(
                    input_updates={"venue_id": venue.id},
                    output_updates={
                        "menu_url": result.menu_url if result else None,
                        "thought_process": result.thought_process if result else None,
                    },
                )
        except Exception as exc:  # noqa: BLE001
            if is_rate_limit_error(exc):
                job.mark_failed(MenuSyncFailedStage.URL, "url_resolution_rate_limited")
            else:
                job.mark_failed(
                    MenuSyncFailedStage.URL,
                    f"url_resolution_error:{exc.__class__.__name__}",
                )
            logger.exception(
                "Menu sync job {} URL resolution failed",
                job.id,
            )
            return

        if result and result.menu_url:
            job.mark_url_resolved(result.menu_url)
            venue.resolved_menu_url = result.menu_url
            resolved = True
            logger.info(
                "Menu sync job {} resolved URL via search: {}",
                job.id,
                result.menu_url,
            )
        else:
            job.mark_no_url_found()
            logger.info(
                "Menu sync job {} found no URL via search",
                job.id,
            )

    try:
        await run_resolution()
    except Exception as exc:  # noqa: BLE001
        if is_rate_limit_error(exc):
            job.mark_failed(MenuSyncFailedStage.URL, "url_resolution_rate_limited")
        else:
            job.mark_failed(
                MenuSyncFailedStage.URL,
                f"url_resolution_error:{exc.__class__.__name__}",
            )
        logger.exception(
            "Menu sync job {} URL resolution unexpected failure",
            job.id,
        )

    if not resolved and job.can_mark_no_url_found:
        job.mark_no_url_found()

    return await commit_and_refresh(session, job)
