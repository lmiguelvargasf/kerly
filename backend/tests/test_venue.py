import datetime
from decimal import Decimal

import httpx

from backend.apps.geo.models import SearchRegionModel
from backend.apps.venues.models import VenueCategory, VenueModel
from backend.apps.venues.services import VenueService


async def test_venue_model_create_and_get(db_sessionmaker) -> None:
    async with db_sessionmaker() as session:
        venue = VenueModel(
            yelp_id="yelp-venue-123",
            name="Example Cafe",
            category=VenueCategory.CAFE,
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
    assert fetched.category == VenueCategory.CAFE
    assert fetched.menu_items_ready_for_macro_sync is False


def test_venue_full_address_with_address2() -> None:
    venue = VenueModel(
        yelp_id="yelp-venue-124",
        name="Example Cafe",
        category=VenueCategory.CAFE,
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
        category=VenueCategory.CAFE,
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
        category=VenueCategory.CAFE,
    )

    assert venue.full_address is None


async def test_venue_is_menu_url_valid_returns_false_when_missing_menu_url(
    mocker,
) -> None:
    venue = VenueModel(
        yelp_id="yelp-venue-210",
        name="Example Cafe",
        category=VenueCategory.CAFE,
        menu_url=None,
    )
    client = mocker.Mock(spec=httpx.AsyncClient)
    client.head = mocker.AsyncMock()

    assert not (await venue.is_menu_url_valid(client))
    client.head.assert_not_called()


async def test_venue_is_menu_url_valid_returns_false_on_http_error(
    mocker,
) -> None:
    menu_url = "https://example.com/menu"
    venue = VenueModel(
        yelp_id="yelp-venue-211",
        name="Example Cafe",
        category=VenueCategory.CAFE,
        menu_url=menu_url,
    )
    request = httpx.Request("HEAD", menu_url)
    client = mocker.Mock(spec=httpx.AsyncClient)
    client.head = mocker.AsyncMock(
        side_effect=httpx.RequestError("boom", request=request)
    )

    assert not (await venue.is_menu_url_valid(client))


async def test_venue_is_menu_url_valid_returns_true_for_2xx(mocker) -> None:
    menu_url = "https://example.com/menu"
    venue = VenueModel(
        yelp_id="yelp-venue-212",
        name="Example Cafe",
        category=VenueCategory.CAFE,
        menu_url=menu_url,
    )
    request = httpx.Request("HEAD", menu_url)
    response = httpx.Response(200, request=request)
    client = mocker.Mock(spec=httpx.AsyncClient)
    client.head = mocker.AsyncMock(return_value=response)

    assert await venue.is_menu_url_valid(client)
    client.head.assert_called_once()
    _, kwargs = client.head.call_args
    assert kwargs["follow_redirects"]


async def test_venue_is_menu_url_valid_returns_false_for_non_2xx(
    mocker,
) -> None:
    menu_url = "https://example.com/menu"
    venue = VenueModel(
        yelp_id="yelp-venue-213",
        name="Example Cafe",
        category=VenueCategory.CAFE,
        menu_url=menu_url,
    )
    request = httpx.Request("HEAD", menu_url)
    response = httpx.Response(500, request=request)
    client = mocker.Mock(spec=httpx.AsyncClient)
    client.head = mocker.AsyncMock(return_value=response)

    assert not (await venue.is_menu_url_valid(client))


async def test_venue_service_list_by_region_filters_bounds_and_deleted(
    db_sessionmaker,
) -> None:
    region = SearchRegionModel(
        name="Region",
        center_latitude=Decimal("37.0"),
        center_longitude=Decimal("-122.0"),
        box_half_width=Decimal("500.0"),
        box_half_height=Decimal("500.0"),
        search_radius=Decimal("200.0"),
    )

    inside_lat = float(region.center_latitude)
    inside_lng = float(region.center_longitude)
    outside_lat = float(region.max_lat) + 0.01

    inside = VenueModel(
        yelp_id="yelp-venue-inside",
        name="Inside Cafe",
        category=VenueCategory.CAFE,
        latitude=inside_lat,
        longitude=inside_lng,
    )
    outside = VenueModel(
        yelp_id="yelp-venue-outside",
        name="Outside Cafe",
        category=VenueCategory.CAFE,
        latitude=outside_lat,
        longitude=inside_lng,
    )
    missing_coords = VenueModel(
        yelp_id="yelp-venue-missing",
        name="Missing Cafe",
        category=VenueCategory.CAFE,
        latitude=None,
        longitude=None,
    )
    deleted = VenueModel(
        yelp_id="yelp-venue-deleted",
        name="Deleted Cafe",
        category=VenueCategory.CAFE,
        latitude=inside_lat,
        longitude=inside_lng,
    )
    deleted.deleted_at = datetime.datetime.now(datetime.UTC)

    async with db_sessionmaker() as session:
        session.add(region)
        session.add_all([inside, outside, missing_coords, deleted])
        await session.commit()

        service = VenueService(session)
        results = await service.list_by_region(region)

    yelp_ids = {venue.yelp_id for venue in results}
    assert yelp_ids == {"yelp-venue-inside"}
