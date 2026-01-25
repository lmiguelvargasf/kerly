import datetime

from google import genai
from google.genai import errors as genai_errors
from loguru import logger
from sqlalchemy.ext.asyncio import AsyncSession

from backend.ai import GeminiModel
from backend.apps.meals.agent.client import is_rate_limit_error
from backend.apps.venues.agent import ExtractedMenu, extract_menu_from_content
from backend.apps.venues.models import (
    MenuIngestionJobModel,
    MenuIngestionJobStatus,
)
from backend.apps.venues.services import MenuIngestionJobService
from backend.apps.venues.session import session_from
from backend.config.base import settings

GEMINI_MODELS = [model.value for model in GeminiModel]

MAX_EXTRACT_ATTEMPTS = 5
SUPPORTED_CONTENT_TYPES = {"html", "pdf", "image"}


async def extract_menu_items(
    job_id: int,
    *,
    client: genai.Client | None = None,
    session: AsyncSession | None = None,
) -> MenuIngestionJobModel:
    async with session_from(session) as db_session:
        service = MenuIngestionJobService(db_session)
        job = await service.get(job_id)
        if job.status == MenuIngestionJobStatus.extracted:
            logger.info("Menu extraction job {} already extracted; skipping", job_id)
            return job
        if job.extract_attempts >= MAX_EXTRACT_ATTEMPTS:
            logger.warning("Menu extraction job {} exceeded max attempts", job_id)
            return job
        if job.status not in {
            MenuIngestionJobStatus.fetched,
            MenuIngestionJobStatus.failed_extract,
        }:
            logger.info(
                "Menu extraction job {} has status {}; skipping",
                job_id,
                job.status.name,
            )
            return job

        content_type = job.content_type_detected
        if not content_type or content_type not in SUPPORTED_CONTENT_TYPES:
            job.status = MenuIngestionJobStatus.failed_extract
            job.last_error = f"unsupported_content_type:{content_type}"
            await service.repository.session.commit()
            return job
        if job.content_blob is None:
            job.status = MenuIngestionJobStatus.failed_extract
            job.last_error = "missing_content_blob"
            await service.repository.session.commit()
            return job

        job.status = MenuIngestionJobStatus.extracting
        job.extract_attempts = (job.extract_attempts or 0) + 1
        job.last_error = None
        await service.repository.session.commit()

        active_client = client or genai.Client(api_key=settings.gemini_api_key)
        logger.info(
            "Starting menu extraction job {} content_type={} models={}",
            job.id,
            content_type,
            ",".join(GEMINI_MODELS),
        )

        extracted: ExtractedMenu | None = None
        for index, model in enumerate(GEMINI_MODELS):
            job.extract_model = model
            logger.info(
                "Attempting menu extraction job {} with model {}",
                job.id,
                model,
            )
            try:
                extracted = await extract_menu_from_content(
                    client=active_client,
                    content_type=content_type,
                    payload=job.content_blob,
                    model=model,
                    session=db_session,
                    job_id=job.id,
                    attempt=(job.extract_attempts or 0) + 1,
                )
                break
            except genai_errors.ClientError as exc:
                if is_rate_limit_error(exc):
                    if index < len(GEMINI_MODELS) - 1:
                        logger.warning(
                            "Menu extraction job {} rate limited on {}; "
                            "trying next model",
                            job.id,
                            model,
                        )
                        continue
                    logger.warning(
                        "Menu extraction job {} rate limited; halting retries",
                        job.id,
                    )
                    job.status = MenuIngestionJobStatus.failed_extract
                    job.last_error = "extract_rate_limited"
                    await service.repository.session.commit()
                    return job
                logger.exception("Menu extraction job {} failed", job.id)
                job.status = MenuIngestionJobStatus.failed_extract
                job.last_error = f"extract_error:{exc.__class__.__name__}"
                await service.repository.session.commit()
                return job
            except Exception as exc:  # noqa: BLE001
                logger.exception("Menu extraction job {} failed", job.id)
                job.status = MenuIngestionJobStatus.failed_extract
                job.last_error = f"extract_error:{exc.__class__.__name__}"
                await service.repository.session.commit()
                return job

        if extracted is None:
            job.status = MenuIngestionJobStatus.failed_extract
            job.last_error = "extract_error:unknown"
            await service.repository.session.commit()
            return job

        job.status = MenuIngestionJobStatus.extracted
        job.extracted_payload = extracted.model_dump(mode="json")
        job.extracted_at = datetime.datetime.now(datetime.UTC)
        job.last_error = None
        await service.repository.session.commit()
        return job
