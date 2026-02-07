from dataclasses import dataclass
from typing import Final

from loguru import logger
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.apps.meals.agents.macro_resolver.agent import MacroResolverAgent
from backend.apps.meals.errors import MacroSyncJobNotFoundError, MenuItemNotFoundError
from backend.apps.meals.models import MacroSyncJobModel, MacroSyncJobStatus
from backend.apps.venues.models import MenuItemModel

from .persist import DEFAULT_MIN_CONFIDENCE, sync_macros_for_job
from .resolver import resolve_macros_for_job
from .selector import list_eligible_menu_item_ids, list_eligible_venue_ids
from .utils import commit_and_refresh

MAX_SYNC_ATTEMPTS: Final[int] = 3


@dataclass(frozen=True)
class MacroSyncRunResult:
    job: MacroSyncJobModel
    resolved: bool
    synced: bool


async def _latest_job_for_menu_item(
    menu_item_id: int,
    *,
    session: AsyncSession,
) -> MacroSyncJobModel | None:
    stmt = (
        select(MacroSyncJobModel)
        .where(MacroSyncJobModel.menu_item_id == menu_item_id)
        .order_by(MacroSyncJobModel.created_at.desc(), MacroSyncJobModel.id.desc())
        .limit(1)
    )
    return await session.scalar(stmt)


async def create_or_reuse_macro_sync_job(
    menu_item_id: int,
    *,
    session: AsyncSession,
) -> MacroSyncJobModel:
    menu_item = await session.get(MenuItemModel, menu_item_id)
    if menu_item is None:
        raise MenuItemNotFoundError(menu_item_id)

    job = await _latest_job_for_menu_item(menu_item_id, session=session)
    if job is not None:
        return job

    job = MacroSyncJobModel(menu_item_id=menu_item_id)
    session.add(job)
    await session.commit()
    await session.refresh(job)
    logger.info("Created macro sync job {} for menu item {}", job.id, menu_item_id)
    return job


async def run_macro_sync_job(
    job_id: int,
    *,
    session: AsyncSession,
    min_confidence: float = DEFAULT_MIN_CONFIDENCE,
    agent: MacroResolverAgent | None = None,
) -> MacroSyncRunResult:
    job = await session.get(MacroSyncJobModel, job_id)
    if job is None:
        raise MacroSyncJobNotFoundError(job_id)

    if job.status == MacroSyncJobStatus.SYNCED:
        return MacroSyncRunResult(job=job, resolved=True, synced=True)

    if not job.is_ready_for_resolve and not job.is_ready_for_sync:
        return MacroSyncRunResult(job=job, resolved=False, synced=False)

    if job.synced_attempts >= MAX_SYNC_ATTEMPTS:
        logger.warning(
            "Macro sync job {} exceeded max attempts {}",
            job.id,
            MAX_SYNC_ATTEMPTS,
        )
        return MacroSyncRunResult(
            job=job, resolved=job.is_resolved_or_synced, synced=False
        )

    attempt = job.start_sync_attempt()
    job = await commit_and_refresh(session, job)

    if job.is_ready_for_resolve:
        resolve_agent = agent or MacroResolverAgent()
        job = await resolve_macros_for_job(
            job.id,
            agent=resolve_agent,
            session=session,
            attempt=attempt,
        )

    resolved = job.is_resolved_or_synced

    if job.is_ready_for_sync:
        job = await sync_macros_for_job(
            job.id,
            session=session,
            min_confidence=min_confidence,
        )

    return MacroSyncRunResult(
        job=job,
        resolved=resolved,
        synced=job.status == MacroSyncJobStatus.SYNCED,
    )


async def run_macro_sync_for_menu_item(
    menu_item_id: int,
    *,
    session: AsyncSession,
    min_confidence: float = DEFAULT_MIN_CONFIDENCE,
    ignore_ready_flag: bool = False,
    agent: MacroResolverAgent | None = None,
) -> MacroSyncRunResult | None:
    if not ignore_ready_flag:
        eligible_ids = await list_eligible_menu_item_ids(
            session=session,
            menu_item_id=menu_item_id,
            ignore_ready_flag=False,
            limit=1,
        )
        if not eligible_ids:
            menu_item = await session.get(MenuItemModel, menu_item_id)
            if menu_item is None:
                raise MenuItemNotFoundError(menu_item_id)
            return None

    job = await create_or_reuse_macro_sync_job(menu_item_id, session=session)
    return await run_macro_sync_job(
        job.id,
        session=session,
        min_confidence=min_confidence,
        agent=agent,
    )


async def run_macro_sync_for_venue(
    venue_id: int,
    *,
    session: AsyncSession,
    min_confidence: float = DEFAULT_MIN_CONFIDENCE,
    ignore_ready_flag: bool = False,
) -> list[MacroSyncRunResult]:
    menu_item_ids = await list_eligible_menu_item_ids(
        session=session,
        venue_id=venue_id,
        ignore_ready_flag=ignore_ready_flag,
    )
    if not menu_item_ids:
        return []

    results: list[MacroSyncRunResult] = []
    for menu_item_id in menu_item_ids:
        result = await run_macro_sync_for_menu_item(
            menu_item_id,
            session=session,
            min_confidence=min_confidence,
            # Items were already selected with the readiness filter above.
            ignore_ready_flag=True,
        )
        if result is not None:
            results.append(result)
    return results


async def list_macro_sync_eligible_venue_ids(
    *,
    session: AsyncSession,
    search_region_id: int,
    limit: int | None = None,
    offset: int | None = None,
    ignore_ready_flag: bool = False,
) -> list[int]:
    return await list_eligible_venue_ids(
        session=session,
        search_region_id=search_region_id,
        limit=limit,
        offset=offset,
        ignore_ready_flag=ignore_ready_flag,
    )
