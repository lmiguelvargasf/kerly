import asyncio
import datetime
import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from enum import StrEnum

from google import genai
from google.genai import errors as genai_errors
from google.genai import types
from loguru import logger
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from backend.apps.meals.models import (
    MacroEnrichmentJobModel,
    MacroEnrichmentJobStatus,
)
from backend.apps.meals.schemas import MacroEnrichmentResolvedPayload
from backend.apps.meals.services import MacroEnrichmentJobService
from backend.apps.venues.models import MenuItemModel, VenueModel
from backend.config.alchemy import alchemy_config
from backend.config.base import settings


class GeminiMacroModel(StrEnum):
    gemini_3_flash_preview = "gemini-3-flash-preview"
    gemini_2_5_flash = "gemini-2.5-flash"


GEMINI_MACRO_MODELS = [model.value for model in GeminiMacroModel]
MAX_RESOLVE_ATTEMPTS = 3


@asynccontextmanager
async def _session_from(
    session: AsyncSession | None,
) -> AsyncIterator[AsyncSession]:
    if session is not None:
        yield session
        return
    async with alchemy_config.get_session() as new_session:
        yield new_session


def _is_rate_limit_error(exc: Exception) -> bool:
    status_code = getattr(exc, "status_code", None)
    if status_code == 429:
        return True
    return "RESOURCE_EXHAUSTED" in str(exc) or "429" in str(exc)


def _build_prompt(*, venue: VenueModel, item: MenuItemModel) -> str:
    venue_snapshot = {
        "name": venue.name,
        "address": venue.full_address,
        "latitude": venue.latitude,
        "longitude": venue.longitude,
        "phone": venue.phone,
        "yelp_url": venue.yelp_url,
        "menu_url": venue.menu_url,
    }
    item_snapshot = {
        "name": item.name,
        "description": item.description,
        "price": str(item.price) if item.price is not None else None,
    }
    return (
        "Estimate nutrition macros for the menu item using only grounded facts. "
        "Return strict JSON that matches the schema. "
        "If you cannot justify a number, return null for that field. "
        "Provide sources as a list of strings. "
        "Include warnings and errors as lists of strings. "
        "Set serving_basis to 'per_item'.\n\n"
        f"Venue: {json.dumps(venue_snapshot, ensure_ascii=False)}\n"
        f"Item: {json.dumps(item_snapshot, ensure_ascii=False)}"
    )


def _normalize_payload(
    payload: MacroEnrichmentResolvedPayload,
) -> dict[str, object]:
    data = payload.model_dump(mode="json")
    if data.get("warnings") is None:
        data["warnings"] = []
    if data.get("errors") is None:
        data["errors"] = []
    if data.get("sources") is None:
        data["sources"] = []
    if not data.get("serving_basis"):
        data["serving_basis"] = "per_item"
    return data


async def resolve_macro_enrichment_job(
    job_id: int,
    *,
    client: genai.Client | None = None,
    session: AsyncSession | None = None,
) -> MacroEnrichmentJobModel:
    async with _session_from(session) as db_session:
        service = MacroEnrichmentJobService(db_session)
        job = await service.get(job_id)
        if job.status in {
            MacroEnrichmentJobStatus.resolved,
            MacroEnrichmentJobStatus.applied,
            MacroEnrichmentJobStatus.skipped_low_confidence,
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
            MacroEnrichmentJobStatus.resolving,
            MacroEnrichmentJobStatus.failed_resolve,
        }:
            logger.info(
                "Macro enrichment job {} has status {}; skipping",
                job_id,
                job.status.name,
            )
            return job
        if job.target_type != "menu_item":
            job.status = MacroEnrichmentJobStatus.failed_resolve
            job.last_error = "unsupported_target_type"
            await service.repository.session.commit()
            return job

        menu_item = await db_session.scalar(
            select(MenuItemModel)
            .options(selectinload(MenuItemModel.venue))
            .where(MenuItemModel.id == job.target_id)
        )
        if menu_item is None or menu_item.venue is None:
            job.status = MacroEnrichmentJobStatus.failed_resolve
            job.last_error = "missing_target"
            await service.repository.session.commit()
            return job

        job.status = MacroEnrichmentJobStatus.resolving
        job.resolve_attempts = (job.resolve_attempts or 0) + 1
        job.last_error = None
        await service.repository.session.commit()

        active_client = client or genai.Client(api_key=settings.gemini_api_key)
        prompt = _build_prompt(venue=menu_item.venue, item=menu_item)

        resolved: MacroEnrichmentResolvedPayload | None = None
        for index, model in enumerate(GEMINI_MACRO_MODELS):
            job.resolve_model = model
            logger.info(
                "Macro enrichment job {} resolving with model {}",
                job.id,
                model,
            )
            try:
                config = types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=MacroEnrichmentResolvedPayload,
                )
                response = await asyncio.to_thread(
                    active_client.models.generate_content,
                    model=model,
                    contents=[prompt],
                    config=config,
                )
                parsed = response.parsed
                if isinstance(parsed, MacroEnrichmentResolvedPayload):
                    resolved = parsed
                else:
                    resolved = MacroEnrichmentResolvedPayload.model_validate(parsed)
                break
            except genai_errors.ClientError as exc:
                if _is_rate_limit_error(exc):
                    if index < len(GEMINI_MACRO_MODELS) - 1:
                        logger.warning(
                            "Macro enrichment job {} rate limited on {}; "
                            "trying next model",
                            job.id,
                            model,
                        )
                        continue
                    logger.warning(
                        "Macro enrichment job {} rate limited; halting retries",
                        job.id,
                    )
                    job.status = MacroEnrichmentJobStatus.failed_resolve
                    job.last_error = "resolve_rate_limited"
                    await service.repository.session.commit()
                    return job
                logger.exception("Macro enrichment job {} failed", job.id)
                job.status = MacroEnrichmentJobStatus.failed_resolve
                job.last_error = f"resolve_error:{exc.__class__.__name__}"
                await service.repository.session.commit()
                return job
            except Exception as exc:  # noqa: BLE001
                logger.exception("Macro enrichment job {} failed", job.id)
                job.status = MacroEnrichmentJobStatus.failed_resolve
                job.last_error = f"resolve_error:{exc.__class__.__name__}"
                await service.repository.session.commit()
                return job

        if resolved is None:
            job.status = MacroEnrichmentJobStatus.failed_resolve
            job.last_error = "resolve_error:unknown"
            await service.repository.session.commit()
            return job

        job.status = MacroEnrichmentJobStatus.resolved
        job.resolved_payload = _normalize_payload(resolved)
        job.resolved_at = datetime.datetime.now(datetime.UTC)
        job.last_error = None
        await service.repository.session.commit()
        return job
