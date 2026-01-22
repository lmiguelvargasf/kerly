import argparse
import asyncio

from loguru import logger
from sqlalchemy import select

from backend.apps.venues.ingestion.fetcher import (
    fetch_menu_ingestion_job,
    normalize_url,
)
from backend.apps.venues.models import VenueModel
from backend.apps.venues.services import MenuIngestionJobService
from backend.config.alchemy import alchemy_config


class MissingMenuUrlError(SystemExit):
    def __init__(self) -> None:
        super().__init__("No menu URL available for the venue.")


class VenueNotFoundError(SystemExit):
    def __init__(self, venue_id: int) -> None:
        super().__init__(f"Venue {venue_id} not found.")


class InvalidMenuUrlError(SystemExit):
    def __init__(self, reason: str) -> None:
        super().__init__(f"Invalid menu URL: {reason}")


async def _dispatch_job(*, venue_id: int, menu_url: str | None = None) -> None:
    async with alchemy_config.get_session() as session:
        venue = await session.get(VenueModel, venue_id)
        if venue is None:
            raise VenueNotFoundError(venue_id)
        url = (menu_url or venue.menu_url or "").strip()
        if not url:
            raise MissingMenuUrlError
        try:
            normalized = normalize_url(url)
        except ValueError as exc:
            raise InvalidMenuUrlError(str(exc)) from exc

        service = MenuIngestionJobService(session)
        job = await service.create(
            {"venue_id": venue.id, "menu_url": normalized},
            auto_commit=True,
        )

    logger.info(
        "Created menu ingestion job #{job_id} for venue #{venue_id}",
        job_id=job.id,
        venue_id=venue.id,
    )
    job = await fetch_menu_ingestion_job(job.id)
    logger.info(
        "Job #{job_id} finished status={status} attempts={attempts} error={error}",
        job_id=job.id,
        status=job.status.name,
        attempts=job.attempts,
        error=job.last_error,
    )


async def _dispatch_all(menu_url: str | None = None) -> None:
    async with alchemy_config.get_session() as session:
        stmt = select(VenueModel.id).where(
            VenueModel.menu_url.is_not(None),
            VenueModel.menu_url != "",
        )
        result = await session.scalars(stmt)
        venue_ids = result.all()

    if not venue_ids:
        logger.info("No venues with a menu_url were found.")
        return

    for venue_id in venue_ids:
        await _dispatch_job(venue_id=venue_id, menu_url=menu_url)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Fetch menu artifacts for venues and persist the results."
    )
    parser.add_argument(
        "--venue-id",
        type=int,
        default=None,
        help="Venue identifier. If omitted, all venues with menus are processed.",
    )
    parser.add_argument(
        "--menu-url",
        default=None,
        help="Optional override for the menu URL (requires --venue-id).",
    )
    args = parser.parse_args()

    if args.menu_url and args.venue_id is None:
        parser.error("--menu-url requires --venue-id.")

    if args.venue_id is not None:
        asyncio.run(_dispatch_job(venue_id=args.venue_id, menu_url=args.menu_url))
    else:
        asyncio.run(_dispatch_all(menu_url=args.menu_url))


if __name__ == "__main__":
    main()
