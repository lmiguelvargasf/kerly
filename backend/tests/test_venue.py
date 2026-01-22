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


def test_venue_full_address_with_address2() -> None:
    venue = VenueModel(
        yelp_id="yelp-venue-124",
        name="Example Cafe",
        category=VenueCategory.cafe,
        address1="647A Kansas St",
        address2="Suite 3",
        city="San Francisco",
        state="CA",
        zip_code="94107",
        country="US",
    )

    assert venue.full_address == "647A Kansas St, Suite 3, San Francisco, CA 94107, US"


def test_venue_full_address_ignores_blank_address2() -> None:
    venue = VenueModel(
        yelp_id="yelp-venue-125",
        name="Example Cafe",
        category=VenueCategory.cafe,
        address1="647A Kansas St",
        address2="",
        city="San Francisco",
        state="CA",
        country="US",
    )

    assert venue.full_address == "647A Kansas St, San Francisco, CA, US"


def test_venue_full_address_none_when_missing() -> None:
    venue = VenueModel(
        yelp_id="yelp-venue-126",
        name="Example Cafe",
        category=VenueCategory.cafe,
    )

    assert venue.full_address is None
