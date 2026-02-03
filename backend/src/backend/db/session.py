from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy.ext.asyncio import AsyncSession

from backend.config.alchemy import alchemy_config


@asynccontextmanager
async def get_session(
    session: AsyncSession | None,
) -> AsyncIterator[AsyncSession]:
    if session is not None:
        yield session
        return
    async with alchemy_config.get_session() as new_session:
        yield new_session


@asynccontextmanager
async def get_session_with_transaction(
    session: AsyncSession | None = None,
) -> AsyncIterator[AsyncSession]:
    async with get_session(session) as resolved_session:
        if resolved_session.in_transaction():
            yield resolved_session
            return
        async with resolved_session.begin():
            yield resolved_session
