from sqlalchemy.ext.asyncio import AsyncSession

from backend.apps.meals.models import MacroSyncJobModel


async def commit_and_refresh(
    session: AsyncSession,
    job: MacroSyncJobModel,
) -> MacroSyncJobModel:
    await session.commit()
    await session.refresh(job)
    return job
