import argparse
import asyncio

from google import genai
from loguru import logger
from sqlalchemy import select

from backend.apps.venues.menu_ingestion.extractor import (
    MAX_EXTRACT_ATTEMPTS,
    extract_menu_items,
)
from backend.apps.venues.models import MenuIngestionJobModel, MenuIngestionJobStatus
from backend.config.alchemy import alchemy_config
from backend.config.base import settings


async def _dispatch_job(
    *,
    job_id: int,
    client: genai.Client,
) -> MenuIngestionJobModel:
    job = await extract_menu_items(job_id, client=client)
    logger.info(
        "Job #{job_id} extraction finished status={status} extract_attempts={attempts} "
        "error={error}",
        job_id=job.id,
        status=job.status.name,
        attempts=job.extract_attempts,
        error=job.last_error,
    )
    return job


async def _dispatch_all(*, venue_id: int | None = None) -> None:
    client = genai.Client(api_key=settings.gemini_api_key)
    async with alchemy_config.get_session() as session:
        conditions = [
            MenuIngestionJobModel.status.in_(
                [
                    MenuIngestionJobStatus.FETCHED,
                    MenuIngestionJobStatus.FAILED_EXTRACT,
                ]
            ),
            MenuIngestionJobModel.extract_attempts < MAX_EXTRACT_ATTEMPTS,
        ]
        if venue_id is not None:
            conditions.append(MenuIngestionJobModel.venue_id == venue_id)
        stmt = (
            select(MenuIngestionJobModel.id)
            .where(*conditions)
            .order_by(MenuIngestionJobModel.id)
        )
        result = await session.scalars(stmt)
        job_ids = result.all()

    if not job_ids:
        logger.info("No menu ingestion jobs ready for extraction.")
        return

    logger.info(
        "Starting extraction for {total} job(s){venue}",
        total=len(job_ids),
        venue=f" venue_id={venue_id}" if venue_id is not None else "",
    )
    successes = 0
    failures = 0

    for job_id in job_ids:
        try:
            job = await _dispatch_job(job_id=job_id, client=client)
            if job.last_error == "extract_rate_limited":
                failures += 1
                logger.warning("Rate limit hit; stopping remaining jobs.")
                break
        except Exception as exc:  # noqa: BLE001
            failures += 1
            logger.error("Failed to process job {}: {}", job_id, exc)
            continue
        if job.status == MenuIngestionJobStatus.EXTRACTED:
            successes += 1
        else:
            failures += 1

    logger.info(
        "Extraction finished total={total} success={successes} failures={failures}",
        total=len(job_ids),
        successes=successes,
        failures=failures,
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Extract menu items from fetched menu artifacts."
    )
    parser.add_argument(
        "--venue-id",
        type=int,
        default=None,
        help="Venue identifier. If omitted, all eligible jobs run.",
    )
    args = parser.parse_args()

    try:
        asyncio.run(_dispatch_all(venue_id=args.venue_id))
    except Exception as exc:
        logger.error("{}", exc)
        raise SystemExit(1) from exc


if __name__ == "__main__":
    main()
