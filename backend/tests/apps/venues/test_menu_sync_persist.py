from backend.apps.venues.menu_sync.persist import sync_menu_items_for_job
from backend.apps.venues.models import (
    MenuSyncJobModel,
    MenuSyncStatus,
    VenueCategory,
    VenueModel,
)


async def test_menu_sync_persist_resets_macro_ready_flag_on_changes(
    db_sessionmaker,
) -> None:
    async with db_sessionmaker() as session:
        venue = VenueModel(
            yelp_id="persist-ready-venue",
            name="Persist Ready Venue",
            category=VenueCategory.RESTAURANT,
            menu_items_ready_for_macro_sync=True,
        )
        session.add(venue)
        await session.flush()

        job = MenuSyncJobModel(
            venue_id=venue.id,
            status=MenuSyncStatus.EXTRACTED,
            final_url="https://example.com/menu",
            extracted_payload={
                "items": [
                    {
                        "position": 0,
                        "name": "Burrito",
                        "description": "Rice and beans",
                    }
                ]
            },
        )
        session.add(job)
        await session.commit()
        job_id = job.id
        venue_id = venue.id

    async with db_sessionmaker() as session:
        result = await sync_menu_items_for_job(job_id, session=session)

    assert result.status == MenuSyncStatus.SYNCED

    async with db_sessionmaker() as session:
        refreshed_venue = await session.get(VenueModel, venue_id)

    assert refreshed_venue is not None
    assert refreshed_venue.menu_items_ready_for_macro_sync is False
