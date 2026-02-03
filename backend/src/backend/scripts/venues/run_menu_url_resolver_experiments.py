"""Run menu URL resolver experiments for a set of venue IDs."""

import argparse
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


class InvalidVenueIdsError(SystemExit):
    def __init__(self, value: str) -> None:
        super().__init__(f"Invalid venue id '{value}'. Use comma-separated integers.")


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
        logger.info(
            "Created menu sync job {} for venue {}",
            job.id,
            venue.id,
        )

        run = None
        result = None
        try:
            logger.info(
                "Resolving menu URL for venue {} (job {}, stage={}, attempt={})",
                venue.id,
                job.id,
                stage,
                attempt,
            )
            async with agent.track_run(
                session=session,
                job=job,
                stage=stage,
                attempt=attempt,
            ) as run:
                logger.info(
                    "Tracking LLM run {} for venue {} (job {})",
                    run.id,
                    venue.id,
                    job.id,
                )
                result = await agent.resolve(venue)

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

            if result.menu_url:
                job.final_url = result.menu_url
                job.status = MenuSyncStatus.URL_RESOLVED
                job.url_resolution_method = URLResolutionMethod.SEARCH
                job.url_validated_at = datetime.now(UTC)
                logger.info(
                    "Resolved menu URL for venue {} (job {}): {}",
                    venue.id,
                    job.id,
                    result.menu_url,
                )
            else:
                job.status = MenuSyncStatus.NO_URL_FOUND
                logger.warning(
                    "No menu URL found for venue {} (job {})",
                    venue.id,
                    job.id,
                )
        except Exception as exc:  # noqa: BLE001
            job.status = MenuSyncStatus.FAILED
            job.failed_stage = MenuSyncFailedStage.URL
            job.error_message = str(exc)
            if run is not None:
                run.input_json = {
                    **(run.input_json or {}),
                    "venue_id": venue.id,
                    "job_id": job.id,
                }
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
    logger.info(
        "Starting URL resolver experiment for {} venue(s) (stage={}, attempt={})",
        len(venue_ids),
        stage,
        attempt,
    )

    for venue_id in venue_ids:
        try:
            await _process_venue(
                venue_id=venue_id,
                agent=agent,
                stage=stage,
                attempt=attempt,
            )
        except Exception:  # noqa: BLE001
            logger.exception(
                "Unexpected failure while processing venue {}",
                venue_id,
            )

    logger.info("Finished URL resolver experiment.")


def _parse_venue_ids(raw_value: str | None) -> list[int]:
    if not raw_value:
        return list(DEFAULT_VENUE_IDS)
    ids: list[int] = []
    for raw in raw_value.split(","):
        value = raw.strip()
        if not value:
            continue
        try:
            ids.append(int(value))
        except ValueError as exc:
            raise InvalidVenueIdsError(value) from exc
    return ids or list(DEFAULT_VENUE_IDS)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run menu URL resolver experiments and create menu sync jobs."
    )
    parser.add_argument(
        "--venue-ids",
        type=str,
        default=None,
        help="Comma-separated list of venue IDs. Defaults to the preset list.",
    )
    args = parser.parse_args()

    try:
        agent = MenuUrlResolverAgent()
        venue_ids = _parse_venue_ids(args.venue_ids)
        asyncio.run(
            _dispatch_all(
                venue_ids=venue_ids,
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
