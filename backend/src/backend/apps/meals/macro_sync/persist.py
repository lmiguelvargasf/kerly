from decimal import ROUND_HALF_UP, Decimal
from typing import Final

from loguru import logger
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from backend.apps.meals.agents.macro_resolver.schemas import MenuItemMacros
from backend.apps.meals.errors import MacroSyncJobNotFoundError
from backend.apps.meals.models import (
    MacroSyncFailedStage,
    MacroSyncJobModel,
    MacroSyncJobStatus,
)
from backend.apps.venues.models import MenuItemMacroStatus, MenuItemModel

from .utils import commit_and_refresh

DEFAULT_MIN_CONFIDENCE: Final[float] = 0.60
DECIMAL_QUANT: Final[Decimal] = Decimal("0.01")


def _to_decimal(value: float) -> Decimal:
    return Decimal(str(value)).quantize(DECIMAL_QUANT, rounding=ROUND_HALF_UP)


async def _mark_menu_item_failed(*, session: AsyncSession, menu_item_id: int) -> None:
    menu_item = await session.get(MenuItemModel, menu_item_id)
    if menu_item is not None:
        menu_item.macro_status = MenuItemMacroStatus.FAILED


async def sync_macros_for_job(
    job_id: int,
    *,
    session: AsyncSession,
    min_confidence: float = DEFAULT_MIN_CONFIDENCE,
) -> MacroSyncJobModel:
    job = await session.get(MacroSyncJobModel, job_id)
    if job is None:
        raise MacroSyncJobNotFoundError(job_id)

    if job.status == MacroSyncJobStatus.SYNCED:
        return job

    if job.is_failed_for_non_sync_stage:
        return job

    if not job.is_ready_for_sync:
        logger.info(
            "Macro sync job {} status {} is not ready for persistence",
            job.id,
            job.status.name,
        )
        return job

    if job.payload is None:
        await _mark_menu_item_failed(session=session, menu_item_id=job.menu_item_id)
        job.mark_failed(
            MacroSyncFailedStage.SYNC,
            "missing_resolved_payload",
            last_error="missing_resolved_payload",
        )
        return await commit_and_refresh(session, job)

    try:
        macros = MenuItemMacros.model_validate(job.payload)
    except ValidationError:
        await _mark_menu_item_failed(session=session, menu_item_id=job.menu_item_id)
        job.mark_failed(
            MacroSyncFailedStage.SYNC,
            "invalid_resolved_payload",
            last_error="invalid_resolved_payload",
        )
        return await commit_and_refresh(session, job)

    if macros.confidence < min_confidence:
        await _mark_menu_item_failed(session=session, menu_item_id=job.menu_item_id)
        job.mark_failed(
            MacroSyncFailedStage.SYNC,
            "low_confidence",
            last_error="low_confidence",
        )
        return await commit_and_refresh(session, job)

    menu_item = await session.get(MenuItemModel, job.menu_item_id)
    if menu_item is None:
        job.mark_failed(
            MacroSyncFailedStage.SYNC,
            "missing_menu_item",
            last_error="missing_menu_item",
        )
        return await commit_and_refresh(session, job)

    try:
        menu_item.calories = macros.calories
        menu_item.protein_g = _to_decimal(macros.protein_g)
        menu_item.carbs_g = _to_decimal(macros.carbs_g)
        menu_item.fat_g = _to_decimal(macros.fat_g)
        menu_item.macro_status = MenuItemMacroStatus.COMPUTED

        job.mark_synced()
        await commit_and_refresh(session, job)
    except Exception as exc:
        logger.exception("Macro sync job {} persistence failed", job_id)
        await session.rollback()
        job = await session.get(MacroSyncJobModel, job_id)
        if job is not None:
            code = f"sync_error:{exc.__class__.__name__}"
            job.mark_failed(MacroSyncFailedStage.SYNC, code, last_error=code)
            await commit_and_refresh(session, job)
        raise
    else:
        return job
