from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal

from loguru import logger
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.apps.venues.ingestion.extractor import ExtractedMenu, ExtractedMenuItem
from backend.apps.venues.menu_ingestion.normalize import (
    make_dedupe_key,
    normalize_name,
    parse_price,
    to_decimal,
)
from backend.apps.venues.models import (
    MenuIngestionJobModel,
    MenuIngestionJobStatus,
    MenuIngestionPersistSummary,
    MenuItemModel,
)


class MenuIngestionJobNotFoundError(LookupError):
    def __init__(self, job_id: int) -> None:
        super().__init__(f"Menu ingestion job {job_id} not found.")


@dataclass(slots=True)
class _PreparedItem:
    item: ExtractedMenuItem
    normalized_name: str
    price: Decimal | None
    calories: int | None
    protein_g: Decimal | None
    carbs_g: Decimal | None
    fat_g: Decimal | None
    dedupe_key: str


def _has_text(value: str | None) -> bool:
    return bool(value and value.strip())


def _merge_payload_item(
    base: ExtractedMenuItem,
    incoming: ExtractedMenuItem,
) -> ExtractedMenuItem:
    merged = base.model_copy(deep=True)
    if not _has_text(merged.description) and _has_text(incoming.description):
        merged.description = incoming.description
    if not _has_text(merged.image_url) and _has_text(incoming.image_url):
        merged.image_url = incoming.image_url
    if not _has_text(merged.price) and _has_text(incoming.price):
        merged.price = incoming.price
    if merged.calories is None and incoming.calories is not None:
        merged.calories = incoming.calories
    if merged.protein_g is None and incoming.protein_g is not None:
        merged.protein_g = incoming.protein_g
    if merged.carbs_g is None and incoming.carbs_g is not None:
        merged.carbs_g = incoming.carbs_g
    if merged.fat_g is None and incoming.fat_g is not None:
        merged.fat_g = incoming.fat_g
    if not merged.categories and incoming.categories:
        merged.categories = incoming.categories
    merged.position = min(merged.position, incoming.position)
    return merged


def _prepare_item(item: ExtractedMenuItem) -> _PreparedItem:
    normalized = normalize_name(item.name)
    parsed_price = parse_price(item.price)
    return _PreparedItem(
        item=item,
        normalized_name=normalized,
        price=parsed_price,
        calories=item.calories,
        protein_g=to_decimal(item.protein_g),
        carbs_g=to_decimal(item.carbs_g),
        fat_g=to_decimal(item.fat_g),
        dedupe_key=make_dedupe_key(normalized, parsed_price),
    )


def _dedupe_payload(items: Iterable[ExtractedMenuItem]) -> dict[str, _PreparedItem]:
    deduped: dict[str, _PreparedItem] = {}
    for item in items:
        prepared = _prepare_item(item)
        existing = deduped.get(prepared.dedupe_key)
        if existing is None:
            deduped[prepared.dedupe_key] = prepared
            continue
        merged_item = _merge_payload_item(existing.item, item)
        deduped[prepared.dedupe_key] = _prepare_item(merged_item)
    return deduped


def _apply_fill_blanks(target: MenuItemModel, source: _PreparedItem) -> bool:
    updated = False
    if not _has_text(target.name) and _has_text(source.item.name):
        target.name = source.item.name
        updated = True
    if not _has_text(target.normalized_name):
        target.normalized_name = source.normalized_name
        updated = True
    if not _has_text(target.dedupe_key):
        target.dedupe_key = source.dedupe_key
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
    if target.position != source.item.position:
        target.position = source.item.position
        updated = True
    return updated


def _build_summary(
    *,
    items_total: int,
    items_created: int,
    items_updated: int,
    items_skipped: int,
    deduped_within_payload: int,
    warnings: list[str],
    confidence: float | None,
    errors: list[str],
) -> MenuIngestionPersistSummary:
    return {
        "items_total": items_total,
        "items_created": items_created,
        "items_updated": items_updated,
        "items_skipped": items_skipped,
        "deduped_within_payload": deduped_within_payload,
        "warnings": warnings,
        "confidence": confidence,
        "errors": errors,
    }


async def persist_menu_items(job_id: int, session: AsyncSession) -> None:
    job = await session.get(MenuIngestionJobModel, job_id)
    if job is None:
        raise MenuIngestionJobNotFoundError(job_id)
    if job.status != MenuIngestionJobStatus.extracted:
        job.status = MenuIngestionJobStatus.failed
        job.last_error = "persist_invalid_status"
        job.persist_summary = _build_summary(
            items_total=0,
            items_created=0,
            items_updated=0,
            items_skipped=0,
            deduped_within_payload=0,
            warnings=[],
            confidence=None,
            errors=["persist_invalid_status"],
        )
        await session.commit()
        return
    if job.extracted_payload is None:
        job.status = MenuIngestionJobStatus.failed
        job.last_error = "persist_missing_payload"
        job.persist_summary = _build_summary(
            items_total=0,
            items_created=0,
            items_updated=0,
            items_skipped=0,
            deduped_within_payload=0,
            warnings=[],
            confidence=None,
            errors=["persist_missing_payload"],
        )
        await session.commit()
        return

    menu = ExtractedMenu.model_validate(job.extracted_payload)
    warnings = list(menu.warnings or [])
    confidence = menu.confidence

    items_total = len(menu.items)
    deduped = _dedupe_payload(menu.items)
    deduped_within_payload = items_total - len(deduped)

    items_created = 0
    items_updated = 0
    items_skipped = 0

    try:
        if deduped:
            existing_items = await session.scalars(
                select(MenuItemModel).where(
                    MenuItemModel.venue_id == job.venue_id,
                    MenuItemModel.dedupe_key.in_(list(deduped.keys())),
                )
            )
            existing_by_key = {item.dedupe_key: item for item in existing_items}
        else:
            existing_by_key = {}

        for prepared in deduped.values():
            existing = existing_by_key.get(prepared.dedupe_key)
            if existing is None:
                session.add(
                    MenuItemModel(
                        venue_id=job.venue_id,
                        position=prepared.item.position,
                        name=prepared.item.name,
                        normalized_name=prepared.normalized_name,
                        dedupe_key=prepared.dedupe_key,
                        description=prepared.item.description,
                        image_url=prepared.item.image_url,
                        price=prepared.price,
                        calories=prepared.calories,
                        protein_g=prepared.protein_g,
                        carbs_g=prepared.carbs_g,
                        fat_g=prepared.fat_g,
                        categories=prepared.item.categories,
                    )
                )
                items_created += 1
                continue
            if _apply_fill_blanks(existing, prepared):
                items_updated += 1
            else:
                items_skipped += 1

        job.status = MenuIngestionJobStatus.done
        job.last_error = None
        job.persist_summary = _build_summary(
            items_total=items_total,
            items_created=items_created,
            items_updated=items_updated,
            items_skipped=items_skipped,
            deduped_within_payload=deduped_within_payload,
            warnings=warnings,
            confidence=confidence,
            errors=[],
        )
        await session.commit()
    except Exception as exc:
        logger.exception("Menu ingestion persist failed for job {}", job_id)
        await session.rollback()
        job = await session.get(MenuIngestionJobModel, job_id)
        if job is not None:
            job.status = MenuIngestionJobStatus.failed
            error = f"persist_error:{exc.__class__.__name__}"
            job.last_error = error
            job.persist_summary = _build_summary(
                items_total=items_total,
                items_created=items_created,
                items_updated=items_updated,
                items_skipped=items_skipped,
                deduped_within_payload=deduped_within_payload,
                warnings=warnings,
                confidence=confidence,
                errors=[error],
            )
            await session.commit()
        raise
