"""Run the full menu sync pipeline (URL resolve -> extract -> persist).

Usage:
    task backend:menu-sync -- --venue-id <VENUE_ID>
    task backend:menu-sync -- --job-id <JOB_ID>
    task backend:menu-sync -- --search-region-id <REGION_ID> --concurrency 4

Example:
    task backend:menu-sync -- --search-region-id 123 --concurrency 4 --limit 50
"""

import argparse
import asyncio
import json
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from pathlib import Path

from loguru import logger
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from backend.apps.geo.models import SearchRegionModel
from backend.apps.venues.menu_sync.runner import (
    MenuSyncRunResult,
    run_menu_sync_for_venue,
    run_menu_sync_job,
)
from backend.apps.venues.models import VenueModel
from backend.config.alchemy import build_connection_string
from backend.db.session import get_session


class MissingArgumentsError(SystemExit):
    def __init__(self) -> None:
        super().__init__(
            "Provide --venue-id, --job-id, or --search-region-id.",
        )


class ConflictingArgumentsError(SystemExit):
    def __init__(self) -> None:
        super().__init__(
            "Use only one of --venue-id, --job-id, or --search-region-id.",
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
class MenuSyncRunOutcome:
    venue_id: int | None
    job_id: int | None
    status: str
    failed_stage: str | None
    url_resolved: bool
    extracted: bool
    synced: bool
    error_message: str | None
    duration_ms: int


def _log_summary(result: MenuSyncRunResult) -> None:
    job = result.job
    summary = job.summary or {}
    logger.info(
        "Menu sync job {} finished status={} failed_stage={} url={} extracted={} "
        "synced={} created={} updated={} skipped={} error={}",
        job.id,
        job.status.name,
        job.failed_stage.name if job.failed_stage else None,
        job.final_url,
        result.extracted,
        result.synced,
        summary.get("created"),
        summary.get("updated"),
        summary.get("skipped"),
        job.error_message,
    )


def _build_outcome(
    result: MenuSyncRunResult,
    *,
    duration_ms: int,
) -> MenuSyncRunOutcome:
    job = result.job
    return MenuSyncRunOutcome(
        venue_id=job.venue_id,
        job_id=job.id,
        status=job.status.name,
        failed_stage=job.failed_stage.name if job.failed_stage else None,
        url_resolved=bool(result.url_resolved),
        extracted=bool(result.extracted),
        synced=bool(result.synced),
        error_message=job.error_message,
        duration_ms=duration_ms,
    )


async def _run_single(
    *,
    venue_id: int | None,
    job_id: int | None,
    session: AsyncSession | None = None,
) -> MenuSyncRunOutcome:
    start = time.perf_counter()
    async with get_session(session) as session:
        if job_id is not None:
            result = await run_menu_sync_job(
                job_id,
                session=session,
            )
        else:
            if venue_id is None:
                raise MissingArgumentsError
            result = await run_menu_sync_for_venue(
                venue_id,
                session=session,
            )

    _log_summary(result)
    duration_ms = int((time.perf_counter() - start) * 1000)
    return _build_outcome(result, duration_ms=duration_ms)


async def _run_single_threaded(
    *,
    venue_id: int | None,
    job_id: int | None,
) -> MenuSyncRunOutcome:
    engine = create_async_engine(build_connection_string())
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    async with session_factory() as session:
        outcome = await _run_single(
            venue_id=venue_id,
            job_id=job_id,
            session=session,
        )
    await engine.dispose()
    return outcome


def _run_single_sync(venue_id: int) -> MenuSyncRunOutcome:
    return asyncio.run(_run_single_threaded(venue_id=venue_id, job_id=None))


async def _load_region_venue_ids(
    *,
    search_region_id: int,
    limit: int | None,
    offset: int | None,
) -> tuple[int, str, list[int]]:
    async with get_session(None) as session:
        region = await session.get(SearchRegionModel, search_region_id)
        if region is None:
            raise SearchRegionNotFoundError(search_region_id)

        min_lat = float(region.min_lat)
        max_lat = float(region.max_lat)
        min_lng = float(region.min_lng)
        max_lng = float(region.max_lng)

        filters = (
            VenueModel.deleted_at.is_(None),
            VenueModel.latitude.isnot(None),
            VenueModel.longitude.isnot(None),
            VenueModel.latitude.between(min_lat, max_lat),
            VenueModel.longitude.between(min_lng, max_lng),
        )

        total_stmt = select(func.count()).select_from(VenueModel).where(*filters)
        total = int((await session.scalar(total_stmt)) or 0)

        stmt = select(VenueModel.id).where(*filters).order_by(VenueModel.id)
        if offset is not None:
            stmt = stmt.offset(offset)
        if limit is not None:
            stmt = stmt.limit(limit)
        result = await session.execute(stmt)
        venue_ids = list(result.scalars())

        region_id = region.id
        region_name = region.name

    logger.info(
        "Loaded search region id={} name={} total_venues={} selected={}",
        region_id,
        region_name,
        total,
        len(venue_ids),
    )
    return region_id, region_name, venue_ids


def _summarize_outcomes(
    outcomes: list[MenuSyncRunOutcome],
) -> dict[str, object]:
    status_counts: dict[str, int] = {}
    error_types: dict[str, int] = {}

    for outcome in outcomes:
        status_counts[outcome.status] = status_counts.get(outcome.status, 0) + 1
        if outcome.status == "error" or outcome.status == "FAILED":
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
    outcomes: list[MenuSyncRunOutcome],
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
    logger.info("Wrote menu sync results to {}", output_dir)


async def _dispatch_region(
    *,
    search_region_id: int,
    concurrency: int,
    limit: int | None,
    offset: int | None,
    output_dir: Path | None,
) -> None:
    region_id, region_name, venue_ids = await _load_region_venue_ids(
        search_region_id=search_region_id,
        limit=limit,
        offset=offset,
    )
    total = len(venue_ids)
    if total == 0:
        logger.info(
            "No venues found for search region id={} name={}",
            region_id,
            region_name,
        )
        return

    logger.info(
        "Starting menu sync for region_id={} name={} venues={} concurrency={}",
        region_id,
        region_name,
        total,
        concurrency,
    )

    run_start = time.perf_counter()
    queue: asyncio.Queue[int] = asyncio.Queue()
    for venue_id in venue_ids:
        queue.put_nowait(venue_id)

    progress = {"started": 0, "done": 0}
    progress_lock = asyncio.Lock()
    results: list[MenuSyncRunOutcome] = []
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
                "Starting menu sync {}/{} venue={}",
                started,
                total,
                venue_id,
            )

            timer_start = time.perf_counter()
            try:
                outcome = await loop.run_in_executor(
                    executor,
                    _run_single_sync,
                    venue_id,
                )
            except Exception as exc:  # noqa: BLE001
                logger.exception("Menu sync failed for venue {}", venue_id)
                duration_ms = int((time.perf_counter() - timer_start) * 1000)
                outcome = MenuSyncRunOutcome(
                    venue_id=venue_id,
                    job_id=None,
                    status="error",
                    failed_stage=None,
                    url_resolved=False,
                    extracted=False,
                    synced=False,
                    error_message=f"{exc.__class__.__name__}: {exc}",
                    duration_ms=duration_ms,
                )

            async with results_lock:
                results.append(outcome)
            async with progress_lock:
                progress["done"] += 1
                done = progress["done"]
            logger.info(
                "Finished menu sync {}/{} venue={} status={}",
                done,
                total,
                venue_id,
                outcome.status,
            )
            queue.task_done()

    workers = [
        asyncio.create_task(_worker(worker_id))
        for worker_id in range(min(concurrency, total))
    ]
    await asyncio.gather(*workers)
    executor.shutdown(wait=True)

    results.sort(key=lambda outcome: (outcome.venue_id or 0, outcome.job_id or 0))
    duration_ms = int((time.perf_counter() - run_start) * 1000)
    summary = _summarize_outcomes(results)
    summary.update(
        {
            "region_id": region_id,
            "region_name": region_name,
            "concurrency": concurrency,
            "limit": limit,
            "offset": offset,
            "duration_ms": duration_ms,
        }
    )

    logger.info(
        "Menu sync region finished region_id={} name={} duration_ms={} total={} "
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
            "Run the menu sync pipeline for a venue, existing job, or search region."
        ),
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
        "--search-region-id",
        type=int,
        default=None,
        help="Search region identifier to run menu sync for.",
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
        help="Offset into the region venue list.",
    )
    parser.add_argument(
        "--output-dir",
        type=str,
        default=None,
        help="Directory to write results.json and summary.json.",
    )
    args = parser.parse_args()

    selected = sum(
        value is not None
        for value in (args.venue_id, args.job_id, args.search_region_id)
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
                )
            )
        else:
            outcome = asyncio.run(
                _run_single(
                    venue_id=args.venue_id,
                    job_id=args.job_id,
                )
            )
            if output_dir is not None:
                summary = _summarize_outcomes([outcome])
                summary.update(
                    {
                        "region_id": None,
                        "region_name": None,
                        "concurrency": None,
                        "limit": None,
                        "offset": None,
                        "duration_ms": outcome.duration_ms,
                    }
                )
                _write_output(
                    output_dir=output_dir,
                    outcomes=[outcome],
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
        logger.error("Menu sync run failed: {}", exc)
        raise SystemExit(1) from exc


if __name__ == "__main__":
    main()
