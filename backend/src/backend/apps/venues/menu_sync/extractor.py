import datetime
from typing import Final

from loguru import logger
from sqlalchemy.ext.asyncio import AsyncSession

from backend.ai import is_rate_limit_error
from backend.apps.venues.agents.menu_extractor.agent import (
    MenuExtractionInput,
    MenuExtractorAgent,
)
from backend.apps.venues.agents.menu_extractor.schemas import Menu
from backend.apps.venues.models import (
    MenuSyncFailedStage,
    MenuSyncJobModel,
    MenuSyncStatus,
)
from backend.db.session import get_session

MAX_EXTRACTION_ATTEMPTS: Final[int] = 3
DEFAULT_EXTRACTION_STAGE: Final[str] = "menu-sync:menu-extractor"


class MenuSyncJobNotFoundError(LookupError):
    def __init__(self, job_id: int) -> None:
        super().__init__(f"Menu sync job {job_id} not found.")


def _normalize_menu_positions(menu: Menu) -> None:
    for index, item in enumerate(menu.items):
        item.position = index


async def extract_menu_for_job(
    job_id: int,
    *,
    agent: MenuExtractorAgent | None = None,
    session: AsyncSession | None = None,
    stage: str = DEFAULT_EXTRACTION_STAGE,
) -> MenuSyncJobModel:
    async with get_session(session) as db_session:
        job = await db_session.get(MenuSyncJobModel, job_id)
        if job is None:
            raise MenuSyncJobNotFoundError(job_id)

        if job.status in {MenuSyncStatus.EXTRACTED, MenuSyncStatus.SYNCED}:
            return job

        if job.status == MenuSyncStatus.FAILED and job.failed_stage not in {
            None,
            MenuSyncFailedStage.EXTRACT,
        }:
            return job

        if job.status != MenuSyncStatus.URL_RESOLVED and not (
            job.status == MenuSyncStatus.FAILED
            and job.failed_stage == MenuSyncFailedStage.EXTRACT
        ):
            logger.info(
                "Menu sync job {} status {} is not ready for extraction",
                job.id,
                job.status.name,
            )
            return job

        if job.extraction_attempts >= MAX_EXTRACTION_ATTEMPTS:
            logger.warning(
                "Menu sync job {} exceeded max extraction attempts",
                job.id,
            )
            return job

        if not job.final_url:
            job.status = MenuSyncStatus.FAILED
            job.failed_stage = MenuSyncFailedStage.EXTRACT
            job.error_message = "missing_final_url"
            await db_session.commit()
            await db_session.refresh(job)
            return job

        job.extraction_attempts = (job.extraction_attempts or 0) + 1
        attempt = job.extraction_attempts
        job.failed_stage = None
        job.error_message = None

        extractor = agent or MenuExtractorAgent()
        menu = None

        try:
            async with extractor.track_run(
                session=db_session,
                job=job,
                stage=stage,
                attempt=attempt,
            ) as run:
                menu = await extractor.resolve(
                    MenuExtractionInput(menu_url=job.final_url)
                )

            if run is not None and menu is not None:
                run.input_json = {
                    **(run.input_json or {}),
                    "job_id": job.id,
                    "venue_id": job.venue_id,
                    "menu_url": job.final_url,
                }
                run.output_json = {
                    **(run.output_json or {}),
                    "menu": menu.model_dump(mode="json"),
                    "item_count": len(menu.items),
                    "confidence": menu.confidence,
                }
                run.confidence = menu.confidence
        except Exception as exc:  # noqa: BLE001
            if is_rate_limit_error(exc):
                job.status = MenuSyncStatus.FAILED
                job.failed_stage = MenuSyncFailedStage.EXTRACT
                job.error_message = "extract_rate_limited"
            else:
                job.status = MenuSyncStatus.FAILED
                job.failed_stage = MenuSyncFailedStage.EXTRACT
                job.error_message = f"extract_error:{exc.__class__.__name__}"
            logger.exception(
                "Menu sync job {} extraction failed",
                job.id,
            )
            await db_session.commit()
            await db_session.refresh(job)
            return job

        if menu is None:
            job.status = MenuSyncStatus.FAILED
            job.failed_stage = MenuSyncFailedStage.EXTRACT
            job.error_message = "extract_error:empty_response"
            await db_session.commit()
            await db_session.refresh(job)
            return job

        _normalize_menu_positions(menu)

        job.status = MenuSyncStatus.EXTRACTED
        job.extracted_payload = menu.model_dump(mode="json")
        job.extracted_at = datetime.datetime.now(datetime.UTC)
        job.failed_stage = None
        job.error_message = None

        await db_session.commit()
        await db_session.refresh(job)
        return job
