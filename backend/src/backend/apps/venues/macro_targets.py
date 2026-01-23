from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from backend.apps.venues.models import MenuItemModel


async def fetch_menu_item_with_venue(
    *,
    session: AsyncSession,
    menu_item_id: int,
) -> MenuItemModel | None:
    return await session.scalar(
        select(MenuItemModel)
        .options(selectinload(MenuItemModel.venue))
        .where(MenuItemModel.id == menu_item_id)
    )
