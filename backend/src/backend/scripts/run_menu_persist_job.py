import argparse
import asyncio

from loguru import logger
from sqlalchemy import select

from backend.apps.venues.menu_ingestion.persist import persist_menu_items
from backend.apps.venues.models import MenuIngestionJobModel, MenuIngestionJobStatus
from backend.config.alchemy import alchemy_config


async def _dispatch_job(*, job_id: int) -> MenuIngestionJobModel | None:
    async with alchemy_config.get_session() as session:
        await persist_menu_items(job_id, session)
        job = await session.get(MenuIngestionJobModel, job_id)
        if job is not None:
            await session.refresh(job)
        return job


async def _dispatch_all(*, venue_id: int | None = None) -> None:
    async with alchemy_config.get_session() as session:
        conditions = [
            MenuIngestionJobModel.status.in_(
                [
                    MenuIngestionJobStatus.EXTRACTED,
                    MenuIngestionJobStatus.VALIDATED,
                ]
            )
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
        logger.info("No menu ingestion jobs ready for persistence.")
        return

    logger.info(
        "Starting persistence for {total} job(s){venue}",
        total=len(job_ids),
        venue=f" venue_id={venue_id}" if venue_id is not None else "",
    )
    successes = 0
    failures = 0

    for job_id in job_ids:
        try:
            job = await _dispatch_job(job_id=job_id)
            if job is None:
                failures += 1
                logger.error("Job {} disappeared during persistence", job_id)
                continue
        except Exception as exc:  # noqa: BLE001
            failures += 1
            logger.error("Failed to process job {}: {}", job_id, exc)
            continue

        if job.status == MenuIngestionJobStatus.DONE:
            summary = job.persist_summary or {}
            logger.info(
                "Job #{job_id} persisted items created={created} updated={updated} "
                "skipped={skipped}",
                job_id=job.id,
                created=summary.get("items_created", 0),
                updated=summary.get("items_updated", 0),
                skipped=summary.get("items_skipped", 0),
            )
            successes += 1
        else:
            failures += 1

    logger.info(
        "Persistence finished total={total} success={successes} failures={failures}",
        total=len(job_ids),
        successes=successes,
        failures=failures,
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Persist extracted menu items into menu item rows."
    )
    parser.add_argument(
        "--venue-id",
        type=int,
        default=None,
        help="Venue identifier. If omitted, all extracted jobs run.",
    )
    args = parser.parse_args()

    try:
        asyncio.run(_dispatch_all(venue_id=args.venue_id))
    except Exception as exc:
        logger.error("{}", exc)
        raise SystemExit(1) from exc


if __name__ == "__main__":
    main()
