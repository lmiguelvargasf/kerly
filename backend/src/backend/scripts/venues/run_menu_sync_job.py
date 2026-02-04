"""Run the full menu sync pipeline (URL resolve -> extract -> persist) for a venue."""

import argparse
import asyncio

from loguru import logger

from backend.apps.venues.menu_sync.runner import (
    run_menu_sync_for_venue,
    run_menu_sync_job,
)
from backend.apps.venues.models import MenuSyncStatus
from backend.db.session import get_session


class MissingArgumentsError(SystemExit):
    def __init__(self) -> None:
        super().__init__("Provide --venue-id or --job-id.")


class ConflictingArgumentsError(SystemExit):
    def __init__(self) -> None:
        super().__init__("Use only one of --venue-id or --job-id, not both.")


async def _dispatch(
    *,
    venue_id: int | None,
    job_id: int | None,
    menu_url: str | None,
) -> None:
    async with get_session(None) as session:
        if job_id is not None:
            job = await run_menu_sync_job(
                job_id,
                preferred_url=menu_url,
                session=session,
            )
        else:
            if venue_id is None:
                raise MissingArgumentsError
            job = await run_menu_sync_for_venue(
                venue_id,
                preferred_url=menu_url,
                session=session,
            )

    summary = job.summary or {}
    logger.info(
        "Menu sync job {} finished status={} failed_stage={} url={} extracted={} "
        "synced={} created={} updated={} skipped={} error={}",
        job.id,
        job.status.name,
        job.failed_stage.name if job.failed_stage else None,
        job.final_url,
        job.extracted_at is not None,
        job.status == MenuSyncStatus.SYNCED,
        summary.get("created"),
        summary.get("updated"),
        summary.get("skipped"),
        job.error_message,
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run the menu sync pipeline for a venue or an existing job.",
    )
    parser.add_argument(
        "--venue-id",
        type=int,
        default=None,
        help="Venue identifier to create a new menu sync job.",
    )
    parser.add_argument(
        "--job-id",
        type=int,
        default=None,
        help="Existing menu sync job identifier to run.",
    )
    parser.add_argument(
        "--menu-url",
        type=str,
        default=None,
        help="Optional menu URL override for this run.",
    )
    args = parser.parse_args()

    if args.venue_id is None and args.job_id is None:
        raise MissingArgumentsError
    if args.venue_id is not None and args.job_id is not None:
        raise ConflictingArgumentsError

    try:
        asyncio.run(
            _dispatch(
                venue_id=args.venue_id,
                job_id=args.job_id,
                menu_url=args.menu_url,
            )
        )
    except (MissingArgumentsError, ConflictingArgumentsError) as exc:
        logger.error("{}", exc)
        raise SystemExit(1) from exc
    except Exception as exc:
        logger.error("Menu sync run failed: {}", exc)
        raise SystemExit(1) from exc


if __name__ == "__main__":
    main()
