"""Run menu URL resolver experiments for a set of venue IDs."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime

from loguru import logger

from backend.apps.venues.agents.menu_url_resolver.agent import MenuUrlResolverAgent
from backend.apps.venues.models import (
    MenuSyncFailedStage,
    MenuSyncJobModel,
    MenuSyncStatus,
    URLResolutionMethod,
    VenueModel,
)
from backend.db.session import get_session_with_transaction

DEFAULT_STAGE = "menu_url_resolver:experimentation"
DEFAULT_VENUE_IDS = [
    1,
    2,
    7,
    8,
    12,
    16,
    22,
    24,
    35,
    47,
    57,
    90,
    18457,
    7723,
    19730,
    1032,
    190,
    3427,
    9607,
]


async def _process_venue(
    *,
    venue_id: int,
    agent: MenuUrlResolverAgent,
    stage: str,
    attempt: int,
) -> None:
    async with get_session_with_transaction() as session:
        venue = await session.get(VenueModel, venue_id)
        if venue is None:
            logger.warning("Venue {} not found; skipping", venue_id)
            return

        job = MenuSyncJobModel(venue_id=venue.id)
        session.add(job)
        await session.flush()

        try:
            async with agent.track_run(
                session=session,
                job=job,
                stage=stage,
                attempt=attempt,
            ):
                result = await agent.resolve(venue)

            if result.menu_url:
                job.final_url = result.menu_url
                job.status = MenuSyncStatus.URL_RESOLVED
                job.url_resolution_method = URLResolutionMethod.SEARCH
                job.url_validated_at = datetime.now(UTC)
            else:
                job.status = MenuSyncStatus.NO_URL_FOUND
        except Exception as exc:  # noqa: BLE001
            job.status = MenuSyncStatus.FAILED
            job.failed_stage = MenuSyncFailedStage.URL
            job.error_message = str(exc)
            logger.exception(
                "Menu URL resolution failed for venue {} (job {})",
                venue.id,
                job.id,
            )
        finally:
            job.url_validation_attempts += 1

        logger.info(
            "Venue {} -> job {} status={} url={}",
            venue.id,
            job.id,
            job.status.name,
            job.final_url,
        )


async def _dispatch_all(
    *,
    venue_ids: list[int],
    agent: MenuUrlResolverAgent,
    stage: str,
    attempt: int,
) -> None:
    logger.info("Starting URL resolver experiment for {} venue(s)", len(venue_ids))

    for venue_id in venue_ids:
        await _process_venue(
            venue_id=venue_id,
            agent=agent,
            stage=stage,
            attempt=attempt,
        )

    logger.info("Finished URL resolver experiment.")


def main() -> None:
    try:
        agent = MenuUrlResolverAgent()
        asyncio.run(
            _dispatch_all(
                venue_ids=DEFAULT_VENUE_IDS,
                agent=agent,
                stage=DEFAULT_STAGE,
                attempt=1,
            )
        )
    except Exception as exc:
        logger.error("{}", exc)
        raise SystemExit(1) from exc


if __name__ == "__main__":
    main()
