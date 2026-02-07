from backend.apps.meals.macro_sync.selector import (
    list_eligible_menu_item_counts_by_venue,
    list_eligible_menu_item_ids,
    list_eligible_venue_ids,
)
from backend.apps.venues.models import (
    MenuItemMacroStatus,
    MenuItemModel,
    VenueCategory,
    VenueModel,
)


async def test_selector_filters_by_ready_flag(db_sessionmaker) -> None:
    async with db_sessionmaker() as session:
        ready_venue = VenueModel(
            yelp_id="selector-ready",
            name="Ready Venue",
            category=VenueCategory.RESTAURANT,
            menu_items_ready_for_macro_sync=True,
        )
        not_ready_venue = VenueModel(
            yelp_id="selector-not-ready",
            name="Not Ready Venue",
            category=VenueCategory.RESTAURANT,
            menu_items_ready_for_macro_sync=False,
        )
        session.add_all([ready_venue, not_ready_venue])
        await session.flush()

        ready_item = MenuItemModel(
            venue_id=ready_venue.id,
            position=0,
            name="Ready Item",
            macro_status=MenuItemMacroStatus.PENDING,
        )
        not_ready_item = MenuItemModel(
            venue_id=not_ready_venue.id,
            position=0,
            name="Not Ready Item",
            macro_status=MenuItemMacroStatus.PENDING,
        )
        session.add_all([ready_item, not_ready_item])
        await session.commit()

    async with db_sessionmaker() as session:
        eligible_default = await list_eligible_menu_item_ids(session=session)
        eligible_ignored = await list_eligible_menu_item_ids(
            session=session,
            ignore_ready_flag=True,
        )

        eligible_venues_default = await list_eligible_venue_ids(session=session)
        eligible_venues_ignored = await list_eligible_venue_ids(
            session=session,
            ignore_ready_flag=True,
        )
        eligible_counts_default = await list_eligible_menu_item_counts_by_venue(
            session=session
        )
        eligible_counts_ignored = await list_eligible_menu_item_counts_by_venue(
            session=session,
            ignore_ready_flag=True,
        )

    assert eligible_default == [ready_item.id]
    assert sorted(eligible_ignored) == sorted([ready_item.id, not_ready_item.id])
    assert eligible_venues_default == [ready_venue.id]
    assert sorted(eligible_venues_ignored) == sorted(
        [ready_venue.id, not_ready_venue.id]
    )
    assert eligible_counts_default == {ready_venue.id: 1}
    assert eligible_counts_ignored == {
        ready_venue.id: 1,
        not_ready_venue.id: 1,
    }


async def test_selector_only_includes_pending_or_failed_items(db_sessionmaker) -> None:
    async with db_sessionmaker() as session:
        venue = VenueModel(
            yelp_id="selector-status-venue",
            name="Status Venue",
            category=VenueCategory.RESTAURANT,
            menu_items_ready_for_macro_sync=True,
        )
        session.add(venue)
        await session.flush()

        pending_item = MenuItemModel(
            venue_id=venue.id,
            position=0,
            name="Pending Item",
            macro_status=MenuItemMacroStatus.PENDING,
        )
        failed_item = MenuItemModel(
            venue_id=venue.id,
            position=1,
            name="Failed Item",
            macro_status=MenuItemMacroStatus.FAILED,
        )
        computed_item = MenuItemModel(
            venue_id=venue.id,
            position=2,
            name="Computed Item",
            macro_status=MenuItemMacroStatus.COMPUTED,
        )
        session.add_all([pending_item, failed_item, computed_item])
        await session.commit()

    async with db_sessionmaker() as session:
        eligible = await list_eligible_menu_item_ids(session=session)

    assert sorted(eligible) == sorted([pending_item.id, failed_item.id])
