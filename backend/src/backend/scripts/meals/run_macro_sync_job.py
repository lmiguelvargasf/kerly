"""Run the macro sync pipeline (resolve -> persist) for menu items.

Usage:
    task backend:macro-sync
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
from backend.apps.meals.macro_sync.selector import (
    list_eligible_menu_item_counts_by_venue,
    list_eligible_venue_ids,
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


class InvalidConcurrencyError(SystemExit):
    def __init__(self, concurrency: int) -> None:
        super().__init__(f"Invalid --concurrency '{concurrency}' (must be >= 1).")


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


def _summarize_outcomes(outcomes: list[MacroSyncRunOutcome]) -> dict[str, object]:
    status_counts: dict[str, int] = {}
    for outcome in outcomes:
        status_counts[outcome.status] = status_counts.get(outcome.status, 0) + 1

    item_outcomes = [
        outcome for outcome in outcomes if outcome.menu_item_id is not None
    ]
    error_outcomes = [
        outcome
        for outcome in outcomes
        if outcome.menu_item_id is None and outcome.status == "ERROR"
    ]
    return {
        "total": len(outcomes),
        "item_outcomes": len(item_outcomes),
        "error_outcomes": len(error_outcomes),
        "status_counts": status_counts,
        "synced": sum(1 for outcome in outcomes if outcome.synced),
        "resolved": sum(1 for outcome in outcomes if outcome.resolved),
    }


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


async def _run_all_eligible_venues(
    *,
    min_confidence: float,
    ignore_ready_flag: bool,
    concurrency: int,
    session: AsyncSession | None = None,
) -> list[MacroSyncRunOutcome]:
    if concurrency < 1:
        raise InvalidConcurrencyError(concurrency)

    async with get_session(session) as db_session:
        venue_ids = await list_eligible_venue_ids(
            session=db_session,
            ignore_ready_flag=ignore_ready_flag,
        )
        planned_counts_by_venue = await list_eligible_menu_item_counts_by_venue(
            session=db_session,
            venue_ids=venue_ids,
            ignore_ready_flag=ignore_ready_flag,
        )

    if not venue_ids:
        logger.info(
            "No eligible venues found for macro sync (ignore_ready_flag={}).",
            ignore_ready_flag,
        )
        return []

    logger.info(
        "Running macro sync for {} eligible venues with {} planned eligible items "
        "(ignore_ready_flag={} concurrency={}).",
        len(venue_ids),
        sum(planned_counts_by_venue.values()),
        ignore_ready_flag,
        concurrency,
    )
    for current_venue_id in venue_ids:
        logger.info(
            "Venue plan venue_id={} planned_eligible_items={}",
            current_venue_id,
            planned_counts_by_venue.get(current_venue_id, 0),
        )

    total = len(venue_ids)
    total_planned_items = sum(planned_counts_by_venue.values())
    outcomes: list[MacroSyncRunOutcome] = []
    queue: asyncio.Queue[int] = asyncio.Queue()
    for current_venue_id in venue_ids:
        queue.put_nowait(current_venue_id)

    progress = {"started": 0, "done": 0, "processed_items": 0, "synced_items": 0}
    progress_lock = asyncio.Lock()
    outcomes_lock = asyncio.Lock()

    async def _worker() -> None:
        while True:
            try:
                current_venue_id = queue.get_nowait()
            except asyncio.QueueEmpty:
                return

            async with progress_lock:
                progress["started"] += 1
                started = progress["started"]
            planned_for_venue = planned_counts_by_venue.get(current_venue_id, 0)
            logger.info(
                "Starting macro sync for venue {}/{} (venue_id={} planned_items={})",
                started,
                total,
                current_venue_id,
                planned_for_venue,
            )

            timer_start = time.perf_counter()
            try:
                venue_outcomes = await _run_venue(
                    venue_id=current_venue_id,
                    min_confidence=min_confidence,
                    ignore_ready_flag=ignore_ready_flag,
                    # AsyncSession instances are not shared across workers.
                    session=None if concurrency > 1 else session,
                )
            except Exception as exc:  # noqa: BLE001
                logger.exception("Macro sync failed for venue {}", current_venue_id)
                venue_outcomes = [
                    MacroSyncRunOutcome(
                        venue_id=current_venue_id,
                        menu_item_id=None,
                        job_id=None,
                        status="ERROR",
                        failed_stage=None,
                        resolved=False,
                        synced=False,
                        error_message=f"{exc.__class__.__name__}: {exc}",
                        duration_ms=int((time.perf_counter() - timer_start) * 1000),
                    )
                ]

            async with outcomes_lock:
                outcomes.extend(venue_outcomes)
            venue_item_outcomes = [
                outcome
                for outcome in venue_outcomes
                if outcome.menu_item_id is not None
            ]
            venue_synced = sum(1 for outcome in venue_item_outcomes if outcome.synced)
            venue_summary = _summarize_outcomes(venue_outcomes)
            async with progress_lock:
                progress["done"] += 1
                progress["processed_items"] += len(venue_item_outcomes)
                progress["synced_items"] += venue_synced
                done = progress["done"]
                synced_items = progress["synced_items"]
                processed_items = progress["processed_items"]
            logger.info(
                "Finished macro sync for venue {}/{} (venue_id={} planned_items={} "
                "processed_items={} synced_items={} status_counts={} "
                "global_synced_items={}/{} global_processed_items={}/{})",
                done,
                total,
                current_venue_id,
                planned_for_venue,
                len(venue_item_outcomes),
                venue_synced,
                venue_summary["status_counts"],
                synced_items,
                total_planned_items,
                processed_items,
                total_planned_items,
            )
            queue.task_done()

    workers = [
        asyncio.create_task(_worker()) for _ in range(min(concurrency, len(venue_ids)))
    ]
    await asyncio.gather(*workers)

    outcomes.sort(
        key=lambda outcome: (
            outcome.venue_id if outcome.venue_id is not None else -1,
            outcome.menu_item_id if outcome.menu_item_id is not None else -1,
            outcome.job_id if outcome.job_id is not None else -1,
        )
    )

    final_summary = _summarize_outcomes(outcomes)
    logger.info(
        "Eligible venues macro sync finished planned_venues={} planned_items={} "
        "processed_item_outcomes={} synced_items={} error_outcomes={} status_counts={}",
        len(venue_ids),
        total_planned_items,
        final_summary["item_outcomes"],
        final_summary["synced"],
        final_summary["error_outcomes"],
        final_summary["status_counts"],
    )

    return outcomes


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Run macro sync for all eligible venues, or a specific menu item/job/venue."
        ),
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
    parser.add_argument(
        "--concurrency",
        type=int,
        default=4,
        help="Parallel workers when running all eligible venues (default: 4).",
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
    if selected > 1:
        raise ConflictingArgumentsError

    try:
        if selected == 0:
            outcomes = asyncio.run(
                _run_all_eligible_venues(
                    min_confidence=args.min_confidence,
                    ignore_ready_flag=args.ignore_ready_flag,
                    concurrency=args.concurrency,
                )
            )
        else:
            outcomes = asyncio.run(
                _run_single(
                    menu_item_id=args.menu_item_id,
                    job_id=args.job_id,
                    venue_id=args.venue_id,
                    min_confidence=args.min_confidence,
                    ignore_ready_flag=args.ignore_ready_flag,
                )
            )

        summary = _summarize_outcomes(outcomes)
        logger.info(
            "Macro sync run complete total_outcomes={} item_outcomes={} "
            "error_outcomes={} status_counts={} resolved={} synced={}",
            summary["total"],
            summary["item_outcomes"],
            summary["error_outcomes"],
            summary["status_counts"],
            summary["resolved"],
            summary["synced"],
        )
    except (
        MissingArgumentsError,
        ConflictingArgumentsError,
        InvalidConcurrencyError,
    ) as exc:
        logger.error("{}", exc)
        raise SystemExit(1) from exc
    except Exception as exc:
        logger.error("Macro sync run failed: {}", exc)
        raise SystemExit(1) from exc


if __name__ == "__main__":
    main()
