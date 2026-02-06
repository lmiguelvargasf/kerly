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
import datetime

from google import genai
from google.genai import errors as genai_errors
from loguru import logger
from sqlalchemy import select

from backend.ai import is_rate_limit_error
from backend.apps.meals.agents.macro_resolver.agent import (
    MacroResolverAgent,
    MacroResolverInput,
)
from backend.apps.meals.agents.macro_resolver.schemas import normalize_macro_payload
from backend.apps.meals.models import MacroEnrichmentJobModel, MacroEnrichmentJobStatus
from backend.apps.meals.services import MacroEnrichmentJobService
from backend.apps.venues.macro_targets import fetch_menu_item_with_venue
from backend.apps.venues.models import MenuItemMacroStatus, MenuItemModel
from backend.config.alchemy import alchemy_config
from backend.config.base import settings

MAX_RESOLVE_ATTEMPTS = 3
DEFAULT_RESOLUTION_STAGE = "macro-enrichment:macro-resolver"
_MISSING_ITEM_NAME = "Unknown menu item"
_MISSING_ITEM_DESCRIPTION = "No description provided."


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


def _to_agent_input(menu_item: MenuItemModel) -> MacroResolverInput:
    item_name = (menu_item.name or "").strip() or _MISSING_ITEM_NAME
    item_description = (
        menu_item.description or ""
    ).strip() or _MISSING_ITEM_DESCRIPTION
    venue = menu_item.venue
    if venue is None:
        raise ValueError("menu_item_missing_venue")
    return MacroResolverInput(
        item_name=item_name,
        item_description=item_description,
        venue_name=(venue.name or "").strip() or None,
        venue_address=(venue.full_address or "").strip() or None,
        menu_url=(venue.menu_url or "").strip() or None,
        price=str(menu_item.price) if menu_item.price is not None else None,
    )


async def _resolve_macro_enrichment_job(
    job_id: int,
    *,
    client: genai.Client | None = None,
) -> MacroEnrichmentJobModel:
    async with alchemy_config.get_session() as session:
        service = MacroEnrichmentJobService(session)
        job = await service.get(job_id)

        if job.status in {
            MacroEnrichmentJobStatus.RESOLVED,
            MacroEnrichmentJobStatus.APPLIED,
            MacroEnrichmentJobStatus.SKIPPED_LOW_CONFIDENCE,
        }:
            logger.info(
                "Macro enrichment job {} already processed; skipping",
                job_id,
            )
            return job

        if job.resolve_attempts >= MAX_RESOLVE_ATTEMPTS:
            logger.warning(
                "Macro enrichment job {} exceeded max resolve attempts",
                job_id,
            )
            return job

        if job.status not in {
            MacroEnrichmentJobStatus.RESOLVING,
            MacroEnrichmentJobStatus.FAILED_RESOLVE,
        }:
            logger.info(
                "Macro enrichment job {} has status {}; skipping",
                job_id,
                job.status.name,
            )
            return job

        if job.target_type != "menu_item":
            job.status = MacroEnrichmentJobStatus.FAILED_RESOLVE
            job.last_error = "unsupported_target_type"
            await session.commit()
            return job

        menu_item = await fetch_menu_item_with_venue(
            session=session,
            menu_item_id=job.target_id,
        )
        if menu_item is None or menu_item.venue is None:
            job.status = MacroEnrichmentJobStatus.FAILED_RESOLVE
            job.last_error = "missing_target"
            await session.commit()
            return job

        job.status = MacroEnrichmentJobStatus.RESOLVING
        job.resolve_attempts = (job.resolve_attempts or 0) + 1
        job.last_error = None
        await session.commit()

        agent = MacroResolverAgent(client=client)
        agent_input = _to_agent_input(menu_item)

        resolved = None
        try:
            async with agent.track_run(
                session=session,
                job=job,
                stage=DEFAULT_RESOLUTION_STAGE,
                attempt=job.resolve_attempts,
            ) as run:
                resolved = await agent.resolve(agent_input)
                run.merge_io(
                    input_updates={
                        "menu_item_id": menu_item.id,
                        "venue_id": menu_item.venue_id,
                        "item_name": menu_item.name,
                    },
                    output_updates={"macros": normalize_macro_payload(resolved)},
                )
                run.confidence = resolved.confidence
        except genai_errors.ClientError as exc:
            if is_rate_limit_error(exc):
                job.status = MacroEnrichmentJobStatus.FAILED_RESOLVE
                job.last_error = "resolve_rate_limited"
                await session.commit()
                return job
            logger.exception("Macro enrichment job {} failed", job.id)
            job.status = MacroEnrichmentJobStatus.FAILED_RESOLVE
            job.last_error = f"resolve_error:{exc.__class__.__name__}"
            await session.commit()
            return job
        except Exception as exc:  # noqa: BLE001
            logger.exception("Macro enrichment job {} failed", job.id)
            job.status = MacroEnrichmentJobStatus.FAILED_RESOLVE
            job.last_error = f"resolve_error:{exc.__class__.__name__}"
            await session.commit()
            return job

        if resolved is None:
            job.status = MacroEnrichmentJobStatus.FAILED_RESOLVE
            job.last_error = "resolve_error:empty_response"
            await session.commit()
            return job

        job.status = MacroEnrichmentJobStatus.RESOLVED
        job.resolve_model = agent.config.model
        job.resolved_payload = normalize_macro_payload(resolved)
        job.resolved_at = datetime.datetime.now(datetime.UTC)
        job.last_error = None
        await session.commit()
        return job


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
            job = await _resolve_macro_enrichment_job(job_id)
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
