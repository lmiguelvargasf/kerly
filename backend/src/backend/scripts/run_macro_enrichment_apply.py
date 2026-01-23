"""Apply resolved macro enrichment jobs to menu items.

This script takes MacroEnrichmentJob records that have been resolved (LLM extraction
complete) and applies the extracted macronutrient data to the actual MenuItemModel
records if the confidence threshold is met.

Two-phase macro enrichment pipeline:
1. Resolve: Extract macros via LLM (run_macro_enrichment_resolve.py)
2. Apply: Persist macros to menu items if confidence >= threshold (this script)
"""

import argparse
import asyncio

from loguru import logger
from sqlalchemy import select

from backend.apps.meals.models import MacroEnrichmentJobModel, MacroEnrichmentJobStatus
from backend.apps.venues.macro_apply import (
    MAX_APPLY_ATTEMPTS,
    apply_macro_enrichment_job,
)
from backend.apps.venues.models import MenuItemModel
from backend.config.alchemy import alchemy_config
from backend.config.base import settings


async def _dispatch_all(
    *,
    venue_id: int | None = None,
    menu_item_id: int | None = None,
    threshold: float,
) -> None:
    async with alchemy_config.get_session() as session:
        stmt = select(MacroEnrichmentJobModel.id).where(
            MacroEnrichmentJobModel.status == MacroEnrichmentJobStatus.resolved,
            MacroEnrichmentJobModel.apply_attempts < MAX_APPLY_ATTEMPTS,
            MacroEnrichmentJobModel.target_type == "menu_item",
        )
        # Join to filter out orphaned jobs targeting deleted menu items.
        stmt = stmt.join(
            MenuItemModel,
            MenuItemModel.id == MacroEnrichmentJobModel.target_id,
        )
        if venue_id is not None:
            stmt = stmt.where(MenuItemModel.venue_id == venue_id)
        if menu_item_id is not None:
            stmt = stmt.where(MenuItemModel.id == menu_item_id)
        result = await session.scalars(stmt.order_by(MacroEnrichmentJobModel.id))
        job_ids = result.all()

    if not job_ids:
        logger.info("No macro enrichment jobs ready for apply.")
        return

    logger.info(
        "Starting macro apply for {total} job(s){venue}",
        total=len(job_ids),
        venue=(
            f" venue_id={venue_id}"
            if venue_id is not None
            else f" menu_item_id={menu_item_id}"
            if menu_item_id is not None
            else ""
        ),
    )

    applied = 0
    skipped = 0
    failed = 0

    for job_id in job_ids:
        try:
            job = await apply_macro_enrichment_job(job_id, threshold=threshold)
            if job.status == MacroEnrichmentJobStatus.applied:
                applied += 1
            elif job.status == MacroEnrichmentJobStatus.skipped_low_confidence:
                skipped += 1
            else:
                failed += 1
        except Exception as exc:  # noqa: BLE001
            failed += 1
            logger.error("Failed to process job {}: {}", job_id, exc)
            continue

    logger.info(
        "Macro apply finished total={total} applied={applied} skipped={skipped} "
        "failed={failed}",
        total=len(job_ids),
        applied=applied,
        skipped=skipped,
        failed=failed,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Apply resolved macros to menu items.")
    filter_group = parser.add_mutually_exclusive_group()
    filter_group.add_argument(
        "--venue-id",
        type=int,
        default=None,
        help="Venue identifier. If omitted, all eligible jobs run.",
    )
    filter_group.add_argument(
        "--menu-item-id",
        type=int,
        default=None,
        help="Menu item identifier. If omitted, all eligible jobs run.",
    )
    parser.add_argument(
        "--threshold",
        type=float,
        default=settings.macro_enrichment_threshold,
        help="Confidence threshold for applying macros.",
    )
    args = parser.parse_args()

    try:
        asyncio.run(
            _dispatch_all(
                venue_id=args.venue_id,
                menu_item_id=args.menu_item_id,
                threshold=args.threshold,
            )
        )
    except Exception as exc:
        logger.error("{}", exc)
        raise SystemExit(1) from exc


if __name__ == "__main__":
    main()
