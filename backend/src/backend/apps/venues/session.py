from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy.ext.asyncio import AsyncSession

from backend.config.alchemy import alchemy_config


@asynccontextmanager
async def session_from(
    session: AsyncSession | None,
) -> AsyncIterator[AsyncSession]:
    if session is not None:
        yield session
        return
    async with alchemy_config.get_session() as new_session:
        yield new_session
