from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Final

from loguru import logger
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.apps.venues.agents.menu_extractor.schemas import Menu, MenuItem
from backend.apps.venues.errors import MenuSyncJobNotFoundError
from backend.apps.venues.models import (
    MenuItemMacroStatus,
    MenuItemModel,
    MenuSyncFailedStage,
    MenuSyncJobModel,
    MenuSyncStatus,
    MenuSyncSummary,
)

from .utils import commit_and_refresh

PRICE_QUANT: Final[Decimal] = Decimal("0.01")


@dataclass(slots=True)
class _PreparedItem:
    item: MenuItem
    price: Decimal | None
    calories: int | None
    protein_g: Decimal | None
    carbs_g: Decimal | None
    fat_g: Decimal | None


def _has_text(value: str | None) -> bool:
    return bool(value and value.strip())


def _to_decimal(value: float | int | None) -> Decimal | None:
    if value is None:
        return None
    return Decimal(str(value)).quantize(PRICE_QUANT, rounding=ROUND_HALF_UP)


def _price_to_decimal(value: float | int | None) -> Decimal | None:
    if value is None:
        return None
    return Decimal(str(value)).quantize(PRICE_QUANT, rounding=ROUND_HALF_UP)


def _prepare_item(item: MenuItem) -> _PreparedItem:
    return _PreparedItem(
        item=item,
        price=_price_to_decimal(item.price),
        calories=item.calories,
        protein_g=_to_decimal(item.protein_g),
        carbs_g=_to_decimal(item.carbs_g),
        fat_g=_to_decimal(item.fat_g),
    )


def _macros_present(
    *,
    calories: int | None,
    protein_g: Decimal | None,
    carbs_g: Decimal | None,
    fat_g: Decimal | None,
) -> bool:
    return (
        calories is not None
        and protein_g is not None
        and carbs_g is not None
        and fat_g is not None
    )


def _macro_status_for(prepared: _PreparedItem) -> MenuItemMacroStatus:
    if _macros_present(
        calories=prepared.calories,
        protein_g=prepared.protein_g,
        carbs_g=prepared.carbs_g,
        fat_g=prepared.fat_g,
    ):
        return MenuItemMacroStatus.COMPUTED
    return MenuItemMacroStatus.PENDING


def _apply_fill_blanks(target: MenuItemModel, source: _PreparedItem) -> bool:
    def _missing_text(value: str | None) -> bool:
        return not _has_text(value)

    def _has_list(value: list[object] | None) -> bool:
        return bool(value)

    def _missing_list(value: list[object] | None) -> bool:
        return not _has_list(value)

    fields = [
        ("name", lambda s: s.item.name, _missing_text, _has_text),
        ("description", lambda s: s.item.description, _missing_text, _has_text),
        ("image_url", lambda s: s.item.image_url, _missing_text, _has_text),
        ("price", lambda s: s.price, lambda v: v is None, lambda v: v is not None),
        (
            "calories",
            lambda s: s.calories,
            lambda v: v is None,
            lambda v: v is not None,
        ),
        (
            "protein_g",
            lambda s: s.protein_g,
            lambda v: v is None,
            lambda v: v is not None,
        ),
        ("carbs_g", lambda s: s.carbs_g, lambda v: v is None, lambda v: v is not None),
        ("fat_g", lambda s: s.fat_g, lambda v: v is None, lambda v: v is not None),
        ("categories", lambda s: s.item.categories, _missing_list, _has_list),
    ]

    updated = False
    for attr, getter, is_missing, has_value in fields:
        current = getattr(target, attr)
        next_value = getter(source)
        if is_missing(current) and has_value(next_value):
            setattr(target, attr, next_value)
            updated = True

    if target.macro_status != MenuItemMacroStatus.COMPUTED and _macros_present(
        calories=target.calories,
        protein_g=target.protein_g,
        carbs_g=target.carbs_g,
        fat_g=target.fat_g,
    ):
        target.macro_status = MenuItemMacroStatus.COMPUTED
        updated = True
    return updated


def _normalize_menu(menu: Menu) -> Menu:
    cleaned_items = [item for item in menu.items if _has_text(item.name)]
    for index, item in enumerate(cleaned_items):
        item.position = index
    return menu.model_copy(update={"items": cleaned_items})


async def sync_menu_items_for_job(
    job_id: int,
    *,
    session: AsyncSession,
) -> MenuSyncJobModel:
    job = await session.get(MenuSyncJobModel, job_id)
    if job is None:
        raise MenuSyncJobNotFoundError(job_id)

    if job.status == MenuSyncStatus.SYNCED:
        return job

    if job.is_failed_for_non_sync_stage:
        return job

    if not job.is_ready_for_sync:
        logger.info(
            "Menu sync job {} status {} is not ready for persistence",
            job.id,
            job.status.name,
        )
        return job

    if job.extracted_payload is None:
        job.mark_failed(MenuSyncFailedStage.SYNC, "missing_extracted_payload")
        return await commit_and_refresh(session, job)

    try:
        menu = Menu.model_validate(job.extracted_payload)
    except ValidationError:
        job.mark_failed(MenuSyncFailedStage.SYNC, "invalid_extracted_payload")
        return await commit_and_refresh(session, job)

    menu = _normalize_menu(menu)
    items_total = len(menu.items)
    items_created = 0
    items_updated = 0
    items_skipped = 0

    try:
        if menu.items:
            positions = [item.position for item in menu.items]
            existing_items = await session.scalars(
                select(MenuItemModel).where(
                    MenuItemModel.venue_id == job.venue_id,
                    MenuItemModel.position.in_(positions),
                )
            )
            existing_by_position = {item.position: item for item in existing_items}
        else:
            existing_by_position = {}

        for item in menu.items:
            prepared = _prepare_item(item)
            existing = existing_by_position.get(prepared.item.position)
            if existing is None:
                session.add(
                    MenuItemModel(
                        venue_id=job.venue_id,
                        position=prepared.item.position,
                        name=prepared.item.name,
                        description=prepared.item.description,
                        image_url=prepared.item.image_url,
                        price=prepared.price,
                        calories=prepared.calories,
                        protein_g=prepared.protein_g,
                        carbs_g=prepared.carbs_g,
                        fat_g=prepared.fat_g,
                        macro_status=_macro_status_for(prepared),
                        categories=prepared.item.categories,
                    )
                )
                items_created += 1
                continue

            if _apply_fill_blanks(existing, prepared):
                items_updated += 1
            else:
                items_skipped += 1

        summary: MenuSyncSummary = {
            "total_items": items_total,
            "created": items_created,
            "updated": items_updated,
            "skipped": items_skipped,
        }
        job.mark_synced(summary)

        await commit_and_refresh(session, job)
    except Exception as exc:
        logger.exception("Menu sync job {} persistence failed", job_id)
        await session.rollback()
        job = await session.get(MenuSyncJobModel, job_id)
        if job is not None:
            job.mark_failed(
                MenuSyncFailedStage.SYNC,
                f"sync_error:{exc.__class__.__name__}",
            )
            await commit_and_refresh(session, job)
        raise
    else:
        return job
