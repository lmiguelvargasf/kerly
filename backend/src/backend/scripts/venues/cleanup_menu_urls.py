"""Validate venue menu URLs and clear invalid entries."""

import argparse
import asyncio
from collections.abc import Sequence

import httpx
from loguru import logger
from sqlalchemy import func, select

from backend.apps.venues.models import VenueModel
from backend.config.alchemy import alchemy_config

DEFAULT_BATCH_SIZE = 200
DEFAULT_TIMEOUT_SECONDS = 10.0


class VenueNotFoundError(SystemExit):
    def __init__(self, venue_id: int) -> None:
        super().__init__(f"Venue {venue_id} not found.")


class InvalidBatchSizeError(SystemExit):
    def __init__(self, batch_size: int) -> None:
        super().__init__(f"Invalid --batch-size '{batch_size}' (must be >= 1).")


class InvalidTimeoutError(SystemExit):
    def __init__(self, timeout: float) -> None:
        super().__init__(f"Invalid --timeout '{timeout}' (must be > 0).")


async def _process_batch(
    venues: Sequence[VenueModel],
    *,
    client: httpx.AsyncClient,
    stats: dict[str, int],
) -> int:
    cleared = 0
    for venue in venues:
        stats["processed"] += 1
        try:
            is_valid = await venue.is_menu_url_valid(client)
        except Exception as exc:  # noqa: BLE001
            stats["errors"] += 1
            logger.error("Menu URL validation failed for venue {}: {}", venue.id, exc)
            continue

        if is_valid:
            stats["valid"] += 1
            continue

        stats["invalid"] += 1
        if venue.menu_url is None:
            stats["empty"] += 1
            continue

        logger.info(
            "Clearing invalid menu_url for venue {} ({})",
            venue.id,
            venue.menu_url,
        )
        venue.menu_url = None
        stats["cleared"] += 1
        cleared += 1

    return cleared


async def _dispatch_all(
    *,
    venue_id: int | None,
    batch_size: int,
    timeout_seconds: float,
) -> None:
    stats = {
        "processed": 0,
        "valid": 0,
        "invalid": 0,
        "cleared": 0,
        "empty": 0,
        "errors": 0,
    }

    timeout = httpx.Timeout(timeout_seconds)
    async with (
        httpx.AsyncClient(timeout=timeout) as client,
        alchemy_config.get_session() as session,
    ):
        if venue_id is not None:
            venue = await session.get(VenueModel, venue_id)
            if venue is None:
                raise VenueNotFoundError(venue_id)

            logger.info("Validating menu_url for venue {}", venue_id)
            cleared = await _process_batch([venue], client=client, stats=stats)
            if cleared:
                await session.commit()
        else:
            total = await session.scalar(select(func.count()).select_from(VenueModel))
            total = int(total or 0)
            if total == 0:
                logger.info("No venues found to validate.")
                return

            logger.info(
                "Starting menu_url validation for {total} venue(s)",
                total=total,
            )

            last_id = 0
            while True:
                stmt = (
                    select(VenueModel)
                    .where(VenueModel.id > last_id)
                    .order_by(VenueModel.id)
                    .limit(batch_size)
                )
                result = await session.scalars(stmt)
                venues = result.all()
                if not venues:
                    break

                last_id = venues[-1].id
                cleared = await _process_batch(venues, client=client, stats=stats)
                if cleared:
                    await session.commit()

                logger.info(
                    "Progress processed={processed}/{total} cleared={cleared} "
                    "invalid={invalid} errors={errors}",
                    processed=stats["processed"],
                    total=total,
                    cleared=stats["cleared"],
                    invalid=stats["invalid"],
                    errors=stats["errors"],
                )

    logger.info(
        "Menu URL validation finished processed={processed} valid={valid} "
        "invalid={invalid} cleared={cleared} empty={empty} errors={errors}",
        processed=stats["processed"],
        valid=stats["valid"],
        invalid=stats["invalid"],
        cleared=stats["cleared"],
        empty=stats["empty"],
        errors=stats["errors"],
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Validate venue menu URLs and clear invalid entries."
    )
    parser.add_argument(
        "--venue-id",
        type=int,
        default=None,
        help="Venue identifier. If omitted, all venues are processed.",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=DEFAULT_BATCH_SIZE,
        help="Number of venues to load per batch.",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=DEFAULT_TIMEOUT_SECONDS,
        help="HTTP timeout in seconds for menu URL checks.",
    )
    args = parser.parse_args()

    if args.batch_size < 1:
        raise InvalidBatchSizeError(args.batch_size)
    if args.timeout <= 0:
        raise InvalidTimeoutError(args.timeout)

    try:
        asyncio.run(
            _dispatch_all(
                venue_id=args.venue_id,
                batch_size=args.batch_size,
                timeout_seconds=args.timeout,
            )
        )
    except (VenueNotFoundError, InvalidBatchSizeError, InvalidTimeoutError) as exc:
        logger.error("{}", exc)
        raise SystemExit(1) from exc
    except Exception as exc:
        logger.error("{}", exc)
        raise SystemExit(1) from exc


if __name__ == "__main__":
    main()
