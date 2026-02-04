from sqlalchemy.ext.asyncio import AsyncSession

from backend.apps.venues.models import MenuSyncJobModel


async def commit_and_refresh(
    session: AsyncSession,
    job: MenuSyncJobModel,
) -> MenuSyncJobModel:
    await session.commit()
    await session.refresh(job)
    return job
