import httpx

from backend.apps.venues.models import VenueCategory, VenueModel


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


def test_venue_is_menu_url_valid_returns_false_when_missing_menu_url(mocker) -> None:
    venue = VenueModel(
        yelp_id="yelp-venue-200",
        name="Example Cafe",
        category=VenueCategory.CAFE,
        menu_url=None,
    )
    client = mocker.Mock(spec=httpx.Client)

    assert venue.is_menu_url_valid(client) is False
    client.head.assert_not_called()


def test_venue_is_menu_url_valid_returns_false_on_http_error(mocker) -> None:
    menu_url = "https://example.com/menu"
    venue = VenueModel(
        yelp_id="yelp-venue-201",
        name="Example Cafe",
        category=VenueCategory.CAFE,
        menu_url=menu_url,
    )
    request = httpx.Request("HEAD", menu_url)
    client = mocker.Mock(spec=httpx.Client)
    client.head.side_effect = httpx.RequestError("boom", request=request)

    assert venue.is_menu_url_valid(client) is False


def test_venue_is_menu_url_valid_returns_true_for_2xx(mocker) -> None:
    menu_url = "https://example.com/menu"
    venue = VenueModel(
        yelp_id="yelp-venue-202",
        name="Example Cafe",
        category=VenueCategory.CAFE,
        menu_url=menu_url,
    )
    request = httpx.Request("HEAD", menu_url)
    response = httpx.Response(204, request=request)
    client = mocker.Mock(spec=httpx.Client)
    client.head.return_value = response
    custom_timeout = httpx.Timeout(1.0)

    assert venue.is_menu_url_valid(client, timeout=custom_timeout) is True
    client.head.assert_called_once()
    _, kwargs = client.head.call_args
    assert kwargs["follow_redirects"] is True
    assert kwargs["timeout"] == custom_timeout


def test_venue_is_menu_url_valid_returns_false_for_non_2xx(mocker) -> None:
    menu_url = "https://example.com/menu"
    venue = VenueModel(
        yelp_id="yelp-venue-203",
        name="Example Cafe",
        category=VenueCategory.CAFE,
        menu_url=menu_url,
    )
    request = httpx.Request("HEAD", menu_url)
    response = httpx.Response(404, request=request)
    client = mocker.Mock(spec=httpx.Client)
    client.head.return_value = response

    assert venue.is_menu_url_valid(client) is False


async def test_venue_is_menu_url_valid_async_returns_false_when_missing_menu_url(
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

    assert await venue.is_menu_url_valid_async(client) is False
    client.head.assert_not_called()


async def test_venue_is_menu_url_valid_async_returns_false_on_http_error(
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

    assert await venue.is_menu_url_valid_async(client) is False


async def test_venue_is_menu_url_valid_async_returns_true_for_2xx(mocker) -> None:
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
    custom_timeout = httpx.Timeout(1.0)

    assert (
        await venue.is_menu_url_valid_async(client, request_timeout=custom_timeout)
        is True
    )
    client.head.assert_called_once()
    _, kwargs = client.head.call_args
    assert kwargs["follow_redirects"] is True
    assert kwargs["timeout"] == custom_timeout


async def test_venue_is_menu_url_valid_async_returns_false_for_non_2xx(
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

    assert await venue.is_menu_url_valid_async(client) is False
