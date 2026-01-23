import datetime
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from google import genai
from google.genai import errors as genai_errors
from loguru import logger
from sqlalchemy.ext.asyncio import AsyncSession

from backend.apps.meals.agent.resolve import resolve_macro_payload
from backend.apps.meals.agent.schema import normalize_macro_payload
from backend.apps.meals.models import MacroEnrichmentJobModel, MacroEnrichmentJobStatus
from backend.apps.meals.services import MacroEnrichmentJobService
from backend.apps.venues.macro_targets import fetch_menu_item_with_venue
from backend.apps.venues.models import MenuItemModel, VenueModel
from backend.config.alchemy import alchemy_config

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


def _build_venue_snapshot(venue: VenueModel) -> dict[str, object | None]:
    return {
        "name": venue.name,
        "address": venue.full_address,
        "latitude": venue.latitude,
        "longitude": venue.longitude,
        "phone": venue.phone,
        "yelp_url": venue.yelp_url,
        "menu_url": venue.menu_url,
    }


def _build_item_snapshot(item: MenuItemModel) -> dict[str, object | None]:
    return {
        "name": item.name,
        "description": item.description,
        "price": str(item.price) if item.price is not None else None,
    }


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

        menu_item = await fetch_menu_item_with_venue(
            session=db_session,
            menu_item_id=job.target_id,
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

        try:
            resolved, model = await resolve_macro_payload(
                venue_snapshot=_build_venue_snapshot(menu_item.venue),
                item_snapshot=_build_item_snapshot(menu_item),
                client=client,
            )
        except genai_errors.ClientError as exc:
            if _is_rate_limit_error(exc):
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

        job.status = MacroEnrichmentJobStatus.resolved
        job.resolve_model = model
        job.resolved_payload = normalize_macro_payload(resolved)
        job.resolved_at = datetime.datetime.now(datetime.UTC)
        job.last_error = None
        await service.repository.session.commit()
        return job
