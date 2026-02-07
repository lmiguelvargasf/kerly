"""Run the macro sync pipeline (resolve -> persist) for menu items.

Usage:
    task backend:macro-sync -- --menu-item-id <MENU_ITEM_ID>
    task backend:macro-sync -- --job-id <JOB_ID>
    task backend:macro-sync -- --venue-id <VENUE_ID>
    task backend:macro-sync -- --search-region-id <REGION_ID> --concurrency 4
"""

import argparse
import asyncio
import json
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from pathlib import Path

from loguru import logger
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from backend.apps.geo.models import SearchRegionModel
from backend.apps.meals.macro_sync.runner import (
    MacroSyncRunResult,
    list_macro_sync_eligible_venue_ids,
    run_macro_sync_for_menu_item,
    run_macro_sync_for_venue,
    run_macro_sync_job,
)
from backend.config.alchemy import build_connection_string
from backend.db.session import get_session


class MissingArgumentsError(SystemExit):
    def __init__(self) -> None:
        super().__init__(
            "Provide --menu-item-id, --job-id, --venue-id, or --search-region-id.",
        )


class ConflictingArgumentsError(SystemExit):
    def __init__(self) -> None:
        super().__init__(
            "Use only one of --menu-item-id, --job-id, --venue-id, "
            "or --search-region-id.",
        )


class SearchRegionNotFoundError(SystemExit):
    def __init__(self, region_id: int) -> None:
        super().__init__(f"Search region id '{region_id}' was not found.")


class InvalidConcurrencyError(SystemExit):
    def __init__(self, concurrency: int) -> None:
        super().__init__(f"Invalid --concurrency '{concurrency}' (must be >= 1).")


class InvalidLimitError(SystemExit):
    def __init__(self, limit: int) -> None:
        super().__init__(f"Invalid --limit '{limit}' (must be >= 1).")


class InvalidOffsetError(SystemExit):
    def __init__(self, offset: int) -> None:
        super().__init__(f"Invalid --offset '{offset}' (must be >= 0).")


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


async def _run_venue_threaded(
    *,
    venue_id: int,
    min_confidence: float,
    ignore_ready_flag: bool,
) -> list[MacroSyncRunOutcome]:
    engine = create_async_engine(build_connection_string())
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    async with session_factory() as session:
        outcomes = await _run_venue(
            venue_id=venue_id,
            min_confidence=min_confidence,
            ignore_ready_flag=ignore_ready_flag,
            session=session,
        )
    await engine.dispose()
    return outcomes


def _run_venue_sync(
    venue_id: int,
    min_confidence: float,
    ignore_ready_flag: bool,
) -> list[MacroSyncRunOutcome]:
    return asyncio.run(
        _run_venue_threaded(
            venue_id=venue_id,
            min_confidence=min_confidence,
            ignore_ready_flag=ignore_ready_flag,
        )
    )


async def _load_region_venue_ids(
    *,
    search_region_id: int,
    limit: int | None,
    offset: int | None,
    ignore_ready_flag: bool,
) -> tuple[int, str, int, list[int]]:
    async with get_session(None) as session:
        region = await session.get(SearchRegionModel, search_region_id)
        if region is None:
            raise SearchRegionNotFoundError(search_region_id)

        total_eligible = len(
            await list_macro_sync_eligible_venue_ids(
                session=session,
                search_region_id=search_region_id,
                ignore_ready_flag=ignore_ready_flag,
            )
        )

        venue_ids = await list_macro_sync_eligible_venue_ids(
            session=session,
            search_region_id=search_region_id,
            limit=limit,
            offset=offset,
            ignore_ready_flag=ignore_ready_flag,
        )

        region_id = region.id
        region_name = region.name

    logger.info(
        "Loaded eligible macro-sync venues region_id={} name={} "
        "eligible_total={} selected={}",
        region_id,
        region_name,
        total_eligible,
        len(venue_ids),
    )
    return region_id, region_name, total_eligible, venue_ids


def _summarize_outcomes(
    outcomes: list[MacroSyncRunOutcome],
) -> dict[str, object]:
    status_counts: dict[str, int] = {}
    error_types: dict[str, int] = {}

    for outcome in outcomes:
        status_counts[outcome.status] = status_counts.get(outcome.status, 0) + 1
        if outcome.status in {"error", "FAILED"}:
            if outcome.status == "error":
                error_type = (
                    outcome.error_message.split(":", 1)[0]
                    if outcome.error_message
                    else "UnknownError"
                )
            elif outcome.failed_stage:
                error_type = f"failed_stage:{outcome.failed_stage}"
            else:
                error_type = "FAILED"
            error_types[error_type] = error_types.get(error_type, 0) + 1

    return {
        "total": len(outcomes),
        "status_counts": status_counts,
        "error_types": error_types,
    }


def _write_output(
    *,
    output_dir: Path,
    outcomes: list[MacroSyncRunOutcome],
    summary: dict[str, object],
) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    results_payload = [asdict(outcome) for outcome in outcomes]
    (output_dir / "results.json").write_text(
        json.dumps(results_payload, indent=2),
        encoding="utf-8",
    )
    (output_dir / "summary.json").write_text(
        json.dumps(summary, indent=2),
        encoding="utf-8",
    )
    logger.info("Wrote macro sync results to {}", output_dir)


async def _dispatch_region(
    *,
    search_region_id: int,
    concurrency: int,
    limit: int | None,
    offset: int | None,
    output_dir: Path | None,
    min_confidence: float,
    ignore_ready_flag: bool,
) -> None:
    region_id, region_name, total_eligible, venue_ids = await _load_region_venue_ids(
        search_region_id=search_region_id,
        limit=limit,
        offset=offset,
        ignore_ready_flag=ignore_ready_flag,
    )
    total = len(venue_ids)
    if total == 0:
        logger.info(
            "No eligible venues found for macro sync region_id={} name={}",
            region_id,
            region_name,
        )
        return

    logger.info(
        "Starting macro sync for region_id={} name={} venues={} concurrency={} "
        "min_confidence={} ignore_ready_flag={}",
        region_id,
        region_name,
        total,
        concurrency,
        min_confidence,
        ignore_ready_flag,
    )

    run_start = time.perf_counter()
    queue: asyncio.Queue[int] = asyncio.Queue()
    for venue_id in venue_ids:
        queue.put_nowait(venue_id)

    progress = {"started": 0, "done": 0}
    progress_lock = asyncio.Lock()
    results: list[MacroSyncRunOutcome] = []
    results_lock = asyncio.Lock()

    loop = asyncio.get_running_loop()
    executor = ThreadPoolExecutor(max_workers=concurrency)

    async def _worker(_worker_id: int) -> None:
        while True:
            try:
                venue_id = queue.get_nowait()
            except asyncio.QueueEmpty:
                return

            async with progress_lock:
                progress["started"] += 1
                started = progress["started"]
            logger.info(
                "Starting macro sync {}/{} venue={}",
                started,
                total,
                venue_id,
            )

            timer_start = time.perf_counter()
            try:
                outcomes = await loop.run_in_executor(
                    executor,
                    _run_venue_sync,
                    venue_id,
                    min_confidence,
                    ignore_ready_flag,
                )
            except Exception as exc:  # noqa: BLE001
                logger.exception("Macro sync failed for venue {}", venue_id)
                duration_ms = int((time.perf_counter() - timer_start) * 1000)
                outcomes = [
                    MacroSyncRunOutcome(
                        venue_id=venue_id,
                        menu_item_id=None,
                        job_id=None,
                        status="error",
                        failed_stage=None,
                        resolved=False,
                        synced=False,
                        error_message=f"{exc.__class__.__name__}: {exc}",
                        duration_ms=duration_ms,
                    )
                ]

            async with results_lock:
                results.extend(outcomes)
            async with progress_lock:
                progress["done"] += 1
                done = progress["done"]
            logger.info(
                "Finished macro sync {}/{} venue={} outcomes={}",
                done,
                total,
                venue_id,
                len(outcomes),
            )
            queue.task_done()

    workers = [
        asyncio.create_task(_worker(worker_id))
        for worker_id in range(min(concurrency, total))
    ]
    await asyncio.gather(*workers)
    executor.shutdown(wait=True)

    results.sort(
        key=lambda outcome: (
            outcome.venue_id or 0,
            outcome.menu_item_id or 0,
            outcome.job_id or 0,
        )
    )
    duration_ms = int((time.perf_counter() - run_start) * 1000)
    summary = _summarize_outcomes(results)
    summary.update(
        {
            "region_id": region_id,
            "region_name": region_name,
            "eligible_total": total_eligible,
            "concurrency": concurrency,
            "limit": limit,
            "offset": offset,
            "duration_ms": duration_ms,
            "min_confidence": min_confidence,
            "ignore_ready_flag": ignore_ready_flag,
        }
    )

    logger.info(
        "Macro sync region finished region_id={} name={} duration_ms={} total={} "
        "status_counts={} error_types={}",
        region_id,
        region_name,
        duration_ms,
        summary.get("total"),
        summary.get("status_counts"),
        summary.get("error_types"),
    )

    if output_dir is not None:
        _write_output(output_dir=output_dir, outcomes=results, summary=summary)


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Run macro sync for a menu item, existing job, venue, or search region."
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
        "--search-region-id",
        type=int,
        default=None,
        help="Search region identifier to run macro sync for eligible venues.",
    )
    parser.add_argument(
        "--concurrency",
        type=int,
        default=4,
        help="Number of parallel workers to use for region runs.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Maximum number of venues to process for region runs.",
    )
    parser.add_argument(
        "--offset",
        type=int,
        default=None,
        help="Offset into the eligible region venue list.",
    )
    parser.add_argument(
        "--output-dir",
        type=str,
        default=None,
        help="Directory to write results.json and summary.json.",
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
            args.search_region_id,
        )
    )
    if selected == 0:
        raise MissingArgumentsError
    if selected > 1:
        raise ConflictingArgumentsError
    if args.concurrency < 1:
        raise InvalidConcurrencyError(args.concurrency)
    if args.limit is not None and args.limit < 1:
        raise InvalidLimitError(args.limit)
    if args.offset is not None and args.offset < 0:
        raise InvalidOffsetError(args.offset)

    try:
        output_dir = Path(args.output_dir) if args.output_dir else None
        if args.search_region_id is not None:
            asyncio.run(
                _dispatch_region(
                    search_region_id=args.search_region_id,
                    concurrency=args.concurrency,
                    limit=args.limit,
                    offset=args.offset,
                    output_dir=output_dir,
                    min_confidence=args.min_confidence,
                    ignore_ready_flag=args.ignore_ready_flag,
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
            if output_dir is not None:
                summary = _summarize_outcomes(outcomes)
                summary.update(
                    {
                        "region_id": None,
                        "region_name": None,
                        "eligible_total": None,
                        "concurrency": None,
                        "limit": None,
                        "offset": None,
                        "duration_ms": sum(o.duration_ms for o in outcomes),
                        "min_confidence": args.min_confidence,
                        "ignore_ready_flag": args.ignore_ready_flag,
                    }
                )
                _write_output(
                    output_dir=output_dir,
                    outcomes=outcomes,
                    summary=summary,
                )
    except (
        MissingArgumentsError,
        ConflictingArgumentsError,
        SearchRegionNotFoundError,
        InvalidConcurrencyError,
        InvalidLimitError,
        InvalidOffsetError,
    ) as exc:
        logger.error("{}", exc)
        raise SystemExit(1) from exc
    except Exception as exc:
        logger.error("Macro sync run failed: {}", exc)
        raise SystemExit(1) from exc


if __name__ == "__main__":
    main()
