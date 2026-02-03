"""Resolve macro enrichment jobs by extracting macronutrient data via LLM.

This script processes menu items and uses Gemini LLM to extract macronutrient
information (protein, carbs, fat, calories) from menu item descriptions.
Results are stored in MacroEnrichmentJob records with status 'resolved'.

Two-phase macro enrichment pipeline:
1. Resolve: Extract macros via LLM (this script)
2. Apply: Persist macros to menu items if confidence >= threshold
   (run_macro_enrichment_apply.py)
"""

import argparse
import asyncio

from loguru import logger
from sqlalchemy import select

from backend.apps.meals.models import MacroEnrichmentJobModel, MacroEnrichmentJobStatus
from backend.apps.venues.macro_resolve import (
    MAX_RESOLVE_ATTEMPTS,
    resolve_macro_enrichment_job,
)
from backend.apps.venues.models import MenuItemMacroStatus, MenuItemModel
from backend.config.alchemy import alchemy_config
from backend.config.base import settings


async def _ensure_job(*, menu_item_id: int) -> int:
    async with alchemy_config.get_session() as session:
        stmt = (
            select(MacroEnrichmentJobModel)
            .where(
                MacroEnrichmentJobModel.target_type == "menu_item",
                MacroEnrichmentJobModel.target_id == menu_item_id,
            )
            .order_by(MacroEnrichmentJobModel.id.desc())
        )
        job = await session.scalar(stmt)
        if job is None:
            job = MacroEnrichmentJobModel(
                target_type="menu_item",
                target_id=menu_item_id,
                apply_threshold=settings.macro_enrichment_threshold,
            )
            session.add(job)
        elif job.apply_threshold != settings.macro_enrichment_threshold:
            job.apply_threshold = settings.macro_enrichment_threshold

        await session.commit()
        return job.id


async def _dispatch_all(
    *,
    venue_id: int | None = None,
    menu_item_id: int | None = None,
) -> None:
    async with alchemy_config.get_session() as session:
        stmt = select(MenuItemModel.id).where(
            MenuItemModel.macro_status.in_(
                [
                    MenuItemMacroStatus.PENDING,
                    MenuItemMacroStatus.FAILED,
                ]
            )
        )
        if venue_id is not None:
            stmt = stmt.where(MenuItemModel.venue_id == venue_id)
        if menu_item_id is not None:
            stmt = stmt.where(MenuItemModel.id == menu_item_id)
        result = await session.scalars(stmt.order_by(MenuItemModel.id))
        menu_item_ids = result.all()

    if not menu_item_ids:
        logger.info("No menu items found for macro resolution.")
        return

    logger.info(
        "Starting macro resolution for {total} menu item(s){venue}",
        total=len(menu_item_ids),
        venue=(
            f" venue_id={venue_id}"
            if venue_id is not None
            else f" menu_item_id={menu_item_id}"
            if menu_item_id is not None
            else ""
        ),
    )

    successes = 0
    failures = 0

    for menu_item_id in menu_item_ids:
        try:
            job_id = await _ensure_job(menu_item_id=menu_item_id)
            job = await resolve_macro_enrichment_job(job_id)
            if job.last_error == "resolve_rate_limited":
                failures += 1
                logger.warning("Rate limit hit; stopping remaining jobs.")
                break
            # Successfully resolved
            if job.status == MacroEnrichmentJobStatus.RESOLVED:
                successes += 1
                continue
            # Still resolving or failed but has retries remaining
            if (
                job.status
                in {
                    MacroEnrichmentJobStatus.RESOLVING,
                    MacroEnrichmentJobStatus.FAILED_RESOLVE,
                }
                and job.resolve_attempts < MAX_RESOLVE_ATTEMPTS
            ):
                failures += 1
                continue
            # Exceeded max resolve attempts or ended in unexpected state
            failures += 1
        except Exception as exc:  # noqa: BLE001
            failures += 1
            logger.error("Failed to process menu item {}: {}", menu_item_id, exc)
            continue

    logger.info(
        "Macro resolution finished total={total} success={successes} "
        "failures={failures}",
        total=len(menu_item_ids),
        successes=successes,
        failures=failures,
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Resolve macros for menu items using Gemini."
    )
    filter_group = parser.add_mutually_exclusive_group()
    filter_group.add_argument(
        "--venue-id",
        type=int,
        default=None,
        help="Venue identifier. If omitted, all menu items run.",
    )
    filter_group.add_argument(
        "--menu-item-id",
        type=int,
        default=None,
        help="Menu item identifier. If omitted, all menu items run.",
    )
    args = parser.parse_args()

    try:
        asyncio.run(
            _dispatch_all(
                venue_id=args.venue_id,
                menu_item_id=args.menu_item_id,
            )
        )
    except Exception as exc:
        logger.error("{}", exc)
        raise SystemExit(1) from exc


if __name__ == "__main__":
    main()
