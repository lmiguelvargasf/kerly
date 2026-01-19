from litestar import Litestar
from litestar.status_codes import HTTP_200_OK, HTTP_400_BAD_REQUEST
from litestar.testing import AsyncTestClient


def build_meal_payload(*, latitude: float, longitude: float) -> dict[str, object]:
    return {
        "weight": 180,
        "weight_unit": "lbs",
        "height": 6,
        "height_unit": "ft",
        "activity_level": "moderate",
        "latitude": latitude,
        "longitude": longitude,
    }


async def test_submit_meal_profile_accepts_valid_location(
    test_client: AsyncTestClient[Litestar],
) -> None:
    response = await test_client.post(
        "/api/meals",
        json=build_meal_payload(latitude=40.7128, longitude=-74.006),
    )

    assert response.status_code == HTTP_200_OK
    payload = response.json()
    assert "message" in payload


async def test_submit_meal_profile_rejects_invalid_location(
    test_client: AsyncTestClient[Litestar],
) -> None:
    response = await test_client.post(
        "/api/meals",
        json=build_meal_payload(latitude=120.0, longitude=200.0),
    )

    assert response.status_code == HTTP_400_BAD_REQUEST
