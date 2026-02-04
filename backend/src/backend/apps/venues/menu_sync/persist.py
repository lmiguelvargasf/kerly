import datetime
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Final

from loguru import logger
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.apps.venues.agents.menu_extractor.schemas import Menu, MenuItem
from backend.apps.venues.models import (
    MenuItemMacroStatus,
    MenuItemModel,
    MenuSyncFailedStage,
    MenuSyncJobModel,
    MenuSyncStatus,
    MenuSyncSummary,
)
from backend.db.session import get_session

PRICE_QUANT: Final[Decimal] = Decimal("0.01")


class MenuSyncJobNotFoundError(LookupError):
    def __init__(self, job_id: int) -> None:
        super().__init__(f"Menu sync job {job_id} not found.")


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
    updated = False
    if not _has_text(target.name) and _has_text(source.item.name):
        target.name = source.item.name
        updated = True
    if target.description is None and _has_text(source.item.description):
        target.description = source.item.description
        updated = True
    if target.image_url is None and _has_text(source.item.image_url):
        target.image_url = source.item.image_url
        updated = True
    if target.price is None and source.price is not None:
        target.price = source.price
        updated = True
    if target.calories is None and source.calories is not None:
        target.calories = source.calories
        updated = True
    if target.protein_g is None and source.protein_g is not None:
        target.protein_g = source.protein_g
        updated = True
    if target.carbs_g is None and source.carbs_g is not None:
        target.carbs_g = source.carbs_g
        updated = True
    if target.fat_g is None and source.fat_g is not None:
        target.fat_g = source.fat_g
        updated = True
    if not target.categories and source.item.categories:
        target.categories = source.item.categories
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
    session: AsyncSession | None = None,
) -> MenuSyncJobModel:
    async with get_session(session) as db_session:
        job = await db_session.get(MenuSyncJobModel, job_id)
        if job is None:
            raise MenuSyncJobNotFoundError(job_id)

        if job.status == MenuSyncStatus.SYNCED:
            return job

        if job.status == MenuSyncStatus.FAILED and job.failed_stage not in {
            None,
            MenuSyncFailedStage.SYNC,
        }:
            return job

        if job.status != MenuSyncStatus.EXTRACTED and not (
            job.status == MenuSyncStatus.FAILED
            and job.failed_stage == MenuSyncFailedStage.SYNC
        ):
            logger.info(
                "Menu sync job {} status {} is not ready for persistence",
                job.id,
                job.status.name,
            )
            return job

        if job.extracted_payload is None:
            job.status = MenuSyncStatus.FAILED
            job.failed_stage = MenuSyncFailedStage.SYNC
            job.error_message = "missing_extracted_payload"
            await db_session.commit()
            await db_session.refresh(job)
            return job

        try:
            menu = Menu.model_validate(job.extracted_payload)
        except ValidationError:
            job.status = MenuSyncStatus.FAILED
            job.failed_stage = MenuSyncFailedStage.SYNC
            job.error_message = "invalid_extracted_payload"
            await db_session.commit()
            await db_session.refresh(job)
            return job

        menu = _normalize_menu(menu)
        items_total = len(menu.items)
        items_created = 0
        items_updated = 0
        items_skipped = 0

        try:
            if menu.items:
                positions = [item.position for item in menu.items]
                existing_items = await db_session.scalars(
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
                    db_session.add(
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

            job.status = MenuSyncStatus.SYNCED
            summary: MenuSyncSummary = {
                "total_items": items_total,
                "created": items_created,
                "updated": items_updated,
                "skipped": items_skipped,
            }
            job.summary = summary
            job.synced_at = datetime.datetime.now(datetime.UTC)
            job.failed_stage = None
            job.error_message = None

            await db_session.commit()
            await db_session.refresh(job)
        except Exception as exc:
            logger.exception("Menu sync job {} persistence failed", job_id)
            await db_session.rollback()
            job = await db_session.get(MenuSyncJobModel, job_id)
            if job is not None:
                job.status = MenuSyncStatus.FAILED
                job.failed_stage = MenuSyncFailedStage.SYNC
                job.error_message = f"sync_error:{exc.__class__.__name__}"
                await db_session.commit()
                await db_session.refresh(job)
            raise
        else:
            return job
