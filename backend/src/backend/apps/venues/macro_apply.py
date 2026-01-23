import datetime
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from backend.apps.meals.models import MacroEnrichmentJobModel, MacroEnrichmentJobStatus
from backend.apps.meals.services import MacroEnrichmentJobService
from backend.apps.venues.models import MenuItemModel
from backend.config.alchemy import alchemy_config
from backend.config.base import settings

MAX_APPLY_ATTEMPTS = 3
MACRO_CALORIE_TOLERANCE = 0.35


@asynccontextmanager
async def _session_from(
    session: AsyncSession | None,
) -> AsyncIterator[AsyncSession]:
    if session is not None:
        yield session
        return
    async with alchemy_config.get_session() as new_session:
        yield new_session


def _to_decimal(value: float) -> Decimal:
    return Decimal(str(value))


def _calorie_consistency_ok(
    *,
    calories: float,
    protein_g: float,
    carbs_g: float,
    fat_g: float,
) -> bool:
    macro_calories = (4 * protein_g) + (4 * carbs_g) + (9 * fat_g)
    if calories <= 0:
        return False
    delta_ratio = abs(macro_calories - calories) / calories
    return delta_ratio <= MACRO_CALORIE_TOLERANCE


def _payload_value(payload: dict[str, object], key: str) -> float | None:
    value = payload.get(key)
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value)
        except ValueError:
            return None
    return None


async def apply_macro_enrichment_job(
    job_id: int,
    *,
    threshold: float | None = None,
    session: AsyncSession | None = None,
) -> MacroEnrichmentJobModel:
    active_threshold = (
        settings.macro_enrichment_threshold if threshold is None else threshold
    )
    async with _session_from(session) as db_session:
        service = MacroEnrichmentJobService(db_session)
        job = await service.get(job_id)
        if job.status in {
            MacroEnrichmentJobStatus.applied,
            MacroEnrichmentJobStatus.skipped_low_confidence,
        }:
            return job
        if job.apply_attempts >= MAX_APPLY_ATTEMPTS:
            return job
        if job.status != MacroEnrichmentJobStatus.resolved:
            return job
        if job.target_type != "menu_item":
            job.status = MacroEnrichmentJobStatus.failed_apply
            job.last_error = "unsupported_target_type"
            await service.repository.session.commit()
            return job

        job.status = MacroEnrichmentJobStatus.applying
        job.apply_attempts = (job.apply_attempts or 0) + 1
        job.last_error = None
        await service.repository.session.commit()

        payload = job.resolved_payload or {}
        confidence = _payload_value(payload, "confidence")
        if confidence is None or confidence < active_threshold:
            job.status = MacroEnrichmentJobStatus.skipped_low_confidence
            job.last_error = "low_confidence"
            await service.repository.session.commit()
            return job

        calories = _payload_value(payload, "calories")
        if calories is None:
            job.status = MacroEnrichmentJobStatus.skipped_low_confidence
            job.last_error = "missing_macro_values"
            await service.repository.session.commit()
            return job
        protein_g = _payload_value(payload, "protein_g")
        if protein_g is None:
            job.status = MacroEnrichmentJobStatus.skipped_low_confidence
            job.last_error = "missing_macro_values"
            await service.repository.session.commit()
            return job
        carbs_g = _payload_value(payload, "carbs_g")
        if carbs_g is None:
            job.status = MacroEnrichmentJobStatus.skipped_low_confidence
            job.last_error = "missing_macro_values"
            await service.repository.session.commit()
            return job
        fat_g = _payload_value(payload, "fat_g")
        if fat_g is None:
            job.status = MacroEnrichmentJobStatus.skipped_low_confidence
            job.last_error = "missing_macro_values"
            await service.repository.session.commit()
            return job
        if min(calories, protein_g, carbs_g, fat_g) < 0:
            job.status = MacroEnrichmentJobStatus.skipped_low_confidence
            job.last_error = "negative_macro_values"
            await service.repository.session.commit()
            return job
        if not _calorie_consistency_ok(
            calories=calories,
            protein_g=protein_g,
            carbs_g=carbs_g,
            fat_g=fat_g,
        ):
            job.status = MacroEnrichmentJobStatus.skipped_low_confidence
            job.last_error = "calorie_inconsistent"
            await service.repository.session.commit()
            return job

        menu_item = await db_session.get(MenuItemModel, job.target_id)
        if menu_item is None:
            job.status = MacroEnrichmentJobStatus.failed_apply
            job.last_error = "missing_target"
            await service.repository.session.commit()
            return job

        menu_item.calories = round(calories)
        menu_item.protein_g = _to_decimal(protein_g)
        menu_item.carbs_g = _to_decimal(carbs_g)
        menu_item.fat_g = _to_decimal(fat_g)

        job.status = MacroEnrichmentJobStatus.applied
        job.applied_at = datetime.datetime.now(datetime.UTC)
        job.last_error = None
        await service.repository.session.commit()
        return job
