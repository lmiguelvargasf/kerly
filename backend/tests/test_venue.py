from backend.apps.venues.models import VenueCategory, VenueModel


async def test_venue_model_create_and_get(db_sessionmaker) -> None:
    async with db_sessionmaker() as session:
        venue = VenueModel(
            yelp_id="yelp-venue-123",
            name="Example Cafe",
            category=VenueCategory.cafe,
            menu_url="https://example.com/menu",
            phone="+14155550123",
            city="San Francisco",
            state="CA",
            country="US",
        )
        session.add(venue)
        await session.commit()
        venue_id = venue.id

    async with db_sessionmaker() as session:
        fetched = await session.get(VenueModel, venue_id)

    assert fetched is not None
    assert fetched.id == venue_id
    assert fetched.yelp_id == "yelp-venue-123"
    assert fetched.category == VenueCategory.cafe
