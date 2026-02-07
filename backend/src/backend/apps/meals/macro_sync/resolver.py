from typing import Final

from loguru import logger
from sqlalchemy.ext.asyncio import AsyncSession

from backend.ai import is_rate_limit_error
from backend.apps.meals.agents.macro_resolver.agent import (
    MacroResolverAgent,
    MacroResolverInput,
)
from backend.apps.meals.errors import MacroSyncJobNotFoundError
from backend.apps.meals.models import (
    MacroSyncFailedStage,
    MacroSyncJobModel,
)
from backend.apps.venues.macro_targets import fetch_menu_item_with_venue

from .utils import commit_and_refresh

DEFAULT_RESOLUTION_STAGE: Final[str] = "macro-sync:macro-resolver"
_MISSING_ITEM_NAME: Final[str] = "Unknown menu item"
_MISSING_ITEM_DESCRIPTION: Final[str] = "No description provided."


def _to_agent_input(
    menu_item_name: str | None,
    description: str | None,
    *,
    venue_name: str | None,
    venue_address: str | None,
) -> MacroResolverInput:
    item_name = (menu_item_name or "").strip() or _MISSING_ITEM_NAME
    item_description = (description or "").strip() or _MISSING_ITEM_DESCRIPTION
    return MacroResolverInput(
        item_name=item_name,
        item_description=item_description,
        venue_name=(venue_name or "").strip() or None,
        venue_address=(venue_address or "").strip() or None,
    )


async def resolve_macros_for_job(
    job_id: int,
    *,
    agent: MacroResolverAgent,
    session: AsyncSession,
    attempt: int,
    stage: str = DEFAULT_RESOLUTION_STAGE,
) -> MacroSyncJobModel:
    job = await session.get(MacroSyncJobModel, job_id)
    if job is None:
        raise MacroSyncJobNotFoundError(job_id)

    if job.is_resolved_or_synced:
        return job

    if job.is_failed_for_non_resolve_stage:
        return job

    if not job.is_ready_for_resolve:
        logger.info(
            "Macro sync job {} status {} is not ready for resolve",
            job.id,
            job.status.name,
        )
        return job

    menu_item = await fetch_menu_item_with_venue(
        session=session,
        menu_item_id=job.menu_item_id,
    )
    if menu_item is None or menu_item.venue is None:
        job.mark_failed(
            MacroSyncFailedStage.RESOLVE,
            "missing_menu_item",
            last_error="missing_menu_item",
        )
        return await commit_and_refresh(session, job)

    input_data = _to_agent_input(
        menu_item.name,
        menu_item.description,
        venue_name=menu_item.venue.name,
        venue_address=menu_item.venue.full_address,
    )

    resolved = None
    try:
        async with agent.track_run(
            session=session,
            job=job,
            stage=stage,
            attempt=attempt,
        ) as run:
            resolved = await agent.resolve(input_data)
            if resolved is not None:
                run.merge_io(
                    input_updates={
                        "menu_item_id": menu_item.id,
                        "venue_id": menu_item.venue_id,
                        "item_name": menu_item.name,
                    },
                    output_updates={
                        "macros": resolved.model_dump(mode="json"),
                    },
                )
                run.confidence = resolved.confidence
    except Exception as exc:  # noqa: BLE001
        if is_rate_limit_error(exc):
            job.mark_failed(
                MacroSyncFailedStage.RESOLVE,
                "resolve_rate_limited",
                last_error="resolve_rate_limited",
            )
        else:
            code = f"resolve_error:{exc.__class__.__name__}"
            job.mark_failed(
                MacroSyncFailedStage.RESOLVE,
                code,
                last_error=code,
            )
        logger.exception("Macro sync job {} resolution failed", job.id)
        return await commit_and_refresh(session, job)

    if resolved is None:
        job.mark_failed(
            MacroSyncFailedStage.RESOLVE,
            "resolve_error:empty_response",
            last_error="resolve_error:empty_response",
        )
        return await commit_and_refresh(session, job)

    job.mark_resolved(resolved.model_dump(mode="json"))
    return await commit_and_refresh(session, job)
