from typing import Final

from sqlalchemy import Select, distinct, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.apps.geo.models import SearchRegionModel
from backend.apps.venues.models import (
    MenuItemMacroStatus,
    MenuItemModel,
    VenueModel,
)

ELIGIBLE_MENU_ITEM_MACRO_STATUSES: Final[tuple[MenuItemMacroStatus, ...]] = (
    MenuItemMacroStatus.PENDING,
    MenuItemMacroStatus.FAILED,
)


def _base_item_query(*, ignore_ready_flag: bool) -> Select[tuple[int]]:
    filters = [
        VenueModel.deleted_at.is_(None),
        MenuItemModel.macro_status.in_(ELIGIBLE_MENU_ITEM_MACRO_STATUSES),
    ]
    if not ignore_ready_flag:
        filters.append(VenueModel.menu_items_ready_for_macro_sync.is_(True))

    return (
        select(MenuItemModel.id)
        .join(VenueModel, VenueModel.id == MenuItemModel.venue_id)
        .where(*filters)
    )


def _base_venue_query(*, ignore_ready_flag: bool) -> Select[tuple[int]]:
    filters = [
        VenueModel.deleted_at.is_(None),
        MenuItemModel.macro_status.in_(ELIGIBLE_MENU_ITEM_MACRO_STATUSES),
    ]
    if not ignore_ready_flag:
        filters.append(VenueModel.menu_items_ready_for_macro_sync.is_(True))

    return (
        select(distinct(VenueModel.id))
        .join(MenuItemModel, MenuItemModel.venue_id == VenueModel.id)
        .where(*filters)
    )


async def list_eligible_menu_item_ids(
    *,
    session: AsyncSession,
    menu_item_id: int | None = None,
    venue_id: int | None = None,
    search_region_id: int | None = None,
    limit: int | None = None,
    offset: int | None = None,
    ignore_ready_flag: bool = False,
) -> list[int]:
    stmt = _base_item_query(ignore_ready_flag=ignore_ready_flag)

    if menu_item_id is not None:
        stmt = stmt.where(MenuItemModel.id == menu_item_id)

    if venue_id is not None:
        stmt = stmt.where(MenuItemModel.venue_id == venue_id)

    if search_region_id is not None:
        region = await session.get(SearchRegionModel, search_region_id)
        if region is None:
            return []
        min_lat = float(region.min_lat)
        max_lat = float(region.max_lat)
        min_lng = float(region.min_lng)
        max_lng = float(region.max_lng)
        stmt = stmt.where(
            VenueModel.latitude.isnot(None),
            VenueModel.longitude.isnot(None),
            VenueModel.latitude.between(min_lat, max_lat),
            VenueModel.longitude.between(min_lng, max_lng),
        )

    stmt = stmt.order_by(MenuItemModel.id)
    if offset is not None:
        stmt = stmt.offset(offset)
    if limit is not None:
        stmt = stmt.limit(limit)

    result = await session.execute(stmt)
    return list(result.scalars())


async def list_eligible_venue_ids(
    *,
    session: AsyncSession,
    venue_id: int | None = None,
    search_region_id: int | None = None,
    limit: int | None = None,
    offset: int | None = None,
    ignore_ready_flag: bool = False,
) -> list[int]:
    stmt = _base_venue_query(ignore_ready_flag=ignore_ready_flag)

    if venue_id is not None:
        stmt = stmt.where(VenueModel.id == venue_id)

    if search_region_id is not None:
        region = await session.get(SearchRegionModel, search_region_id)
        if region is None:
            return []
        min_lat = float(region.min_lat)
        max_lat = float(region.max_lat)
        min_lng = float(region.min_lng)
        max_lng = float(region.max_lng)
        stmt = stmt.where(
            VenueModel.latitude.isnot(None),
            VenueModel.longitude.isnot(None),
            VenueModel.latitude.between(min_lat, max_lat),
            VenueModel.longitude.between(min_lng, max_lng),
        )

    stmt = stmt.order_by(VenueModel.id)
    if offset is not None:
        stmt = stmt.offset(offset)
    if limit is not None:
        stmt = stmt.limit(limit)

    result = await session.execute(stmt)
    return list(result.scalars())
