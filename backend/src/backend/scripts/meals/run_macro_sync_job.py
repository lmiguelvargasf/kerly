"""Run the macro sync pipeline (resolve -> persist) for menu items.

Usage:
    task backend:macro-sync -- --menu-item-id <MENU_ITEM_ID>
    task backend:macro-sync -- --job-id <JOB_ID>
    task backend:macro-sync -- --venue-id <VENUE_ID>
"""

import argparse
import asyncio
import time
from dataclasses import dataclass

from loguru import logger
from sqlalchemy.ext.asyncio import AsyncSession

from backend.apps.meals.macro_sync.runner import (
    MacroSyncRunResult,
    run_macro_sync_for_menu_item,
    run_macro_sync_for_venue,
    run_macro_sync_job,
)
from backend.db.session import get_session


class MissingArgumentsError(SystemExit):
    def __init__(self) -> None:
        super().__init__("Provide --menu-item-id, --job-id, or --venue-id.")


class ConflictingArgumentsError(SystemExit):
    def __init__(self) -> None:
        super().__init__(
            "Use only one of --menu-item-id, --job-id, or --venue-id.",
        )


@dataclass(frozen=True)
class MacroSyncRunOutcome:
    venue_id: int | None
    menu_item_id: int | None
    job_id: int | None
    status: str
    failed_stage: str | None
    resolved: bool
    synced: bool
    error_message: str | None
    duration_ms: int


def _build_outcome(
    result: MacroSyncRunResult,
    *,
    duration_ms: int,
    venue_id: int | None = None,
) -> MacroSyncRunOutcome:
    job = result.job
    return MacroSyncRunOutcome(
        venue_id=venue_id,
        menu_item_id=job.menu_item_id,
        job_id=job.id,
        status=job.status.name,
        failed_stage=job.failed_stage.name if job.failed_stage else None,
        resolved=bool(result.resolved),
        synced=bool(result.synced),
        error_message=job.error_message,
        duration_ms=duration_ms,
    )


def _log_result(result: MacroSyncRunResult) -> None:
    job = result.job
    logger.info(
        "Macro sync job {} finished status={} failed_stage={} menu_item={} resolved={} "
        "synced={} error={}",
        job.id,
        job.status.name,
        job.failed_stage.name if job.failed_stage else None,
        job.menu_item_id,
        result.resolved,
        result.synced,
        job.error_message,
    )


async def _run_menu_item(
    *,
    menu_item_id: int,
    min_confidence: float,
    ignore_ready_flag: bool,
    session: AsyncSession | None = None,
) -> list[MacroSyncRunOutcome]:
    start = time.perf_counter()
    async with get_session(session) as db_session:
        result = await run_macro_sync_for_menu_item(
            menu_item_id,
            session=db_session,
            min_confidence=min_confidence,
            ignore_ready_flag=ignore_ready_flag,
        )

    duration_ms = int((time.perf_counter() - start) * 1000)
    if result is None:
        return [
            MacroSyncRunOutcome(
                venue_id=None,
                menu_item_id=menu_item_id,
                job_id=None,
                status="SKIPPED",
                failed_stage=None,
                resolved=False,
                synced=False,
                error_message="not_ready_for_macro_sync",
                duration_ms=duration_ms,
            )
        ]

    _log_result(result)
    return [_build_outcome(result, duration_ms=duration_ms)]


async def _run_job(
    *,
    job_id: int,
    min_confidence: float,
    session: AsyncSession | None = None,
) -> list[MacroSyncRunOutcome]:
    start = time.perf_counter()
    async with get_session(session) as db_session:
        result = await run_macro_sync_job(
            job_id,
            session=db_session,
            min_confidence=min_confidence,
        )

    _log_result(result)
    duration_ms = int((time.perf_counter() - start) * 1000)
    return [_build_outcome(result, duration_ms=duration_ms)]


async def _run_venue(
    *,
    venue_id: int,
    min_confidence: float,
    ignore_ready_flag: bool,
    session: AsyncSession | None = None,
) -> list[MacroSyncRunOutcome]:
    start = time.perf_counter()
    async with get_session(session) as db_session:
        results = await run_macro_sync_for_venue(
            venue_id,
            session=db_session,
            min_confidence=min_confidence,
            ignore_ready_flag=ignore_ready_flag,
        )

    duration_ms = int((time.perf_counter() - start) * 1000)
    if not results:
        return [
            MacroSyncRunOutcome(
                venue_id=venue_id,
                menu_item_id=None,
                job_id=None,
                status="SKIPPED",
                failed_stage=None,
                resolved=False,
                synced=False,
                error_message="no_eligible_menu_items",
                duration_ms=duration_ms,
            )
        ]

    outcomes: list[MacroSyncRunOutcome] = []
    for result in results:
        _log_result(result)
        outcomes.append(
            _build_outcome(result, duration_ms=duration_ms, venue_id=venue_id)
        )
    return outcomes


async def _run_single(
    *,
    menu_item_id: int | None,
    job_id: int | None,
    venue_id: int | None,
    min_confidence: float,
    ignore_ready_flag: bool,
    session: AsyncSession | None = None,
) -> list[MacroSyncRunOutcome]:
    if menu_item_id is not None:
        return await _run_menu_item(
            menu_item_id=menu_item_id,
            min_confidence=min_confidence,
            ignore_ready_flag=ignore_ready_flag,
            session=session,
        )

    if job_id is not None:
        return await _run_job(
            job_id=job_id,
            min_confidence=min_confidence,
            session=session,
        )

    if venue_id is not None:
        return await _run_venue(
            venue_id=venue_id,
            min_confidence=min_confidence,
            ignore_ready_flag=ignore_ready_flag,
            session=session,
        )

    raise MissingArgumentsError


def main() -> None:
    parser = argparse.ArgumentParser(
        description=("Run macro sync for a menu item, existing job, or venue."),
    )
    parser.add_argument(
        "--menu-item-id",
        type=int,
        default=None,
        help="Menu item identifier to create/reuse and run a macro sync job.",
    )
    parser.add_argument(
        "--job-id",
        type=int,
        default=None,
        help="Existing macro sync job identifier to run.",
    )
    parser.add_argument(
        "--venue-id",
        type=int,
        default=None,
        help="Venue identifier to run macro sync for eligible menu items.",
    )
    parser.add_argument(
        "--min-confidence",
        type=float,
        default=0.60,
        help="Minimum confidence required to persist macros.",
    )
    parser.add_argument(
        "--ignore-ready-flag",
        action="store_true",
        help="Include venues not marked as ready for macro sync.",
    )
    args = parser.parse_args()

    selected = sum(
        value is not None
        for value in (
            args.menu_item_id,
            args.job_id,
            args.venue_id,
        )
    )
    if selected == 0:
        raise MissingArgumentsError
    if selected > 1:
        raise ConflictingArgumentsError

    try:
        asyncio.run(
            _run_single(
                menu_item_id=args.menu_item_id,
                job_id=args.job_id,
                venue_id=args.venue_id,
                min_confidence=args.min_confidence,
                ignore_ready_flag=args.ignore_ready_flag,
            )
        )
    except (
        MissingArgumentsError,
        ConflictingArgumentsError,
    ) as exc:
        logger.error("{}", exc)
        raise SystemExit(1) from exc
    except Exception as exc:
        logger.error("Macro sync run failed: {}", exc)
        raise SystemExit(1) from exc


if __name__ == "__main__":
    main()
