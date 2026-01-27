from functools import cached_property
from typing import Any

import httpx
from pydantic_settings import BaseSettings

from backend.apps.geo.ingestion.search_grid import Point

from .errors import YelpApiError


class YelpSettings(BaseSettings):
    yelp_api_key: str
    base_url: str = "https://api.yelp.com/v3/businesses/search"
    page_size: int = 50
    requests_per_second: int = 5
    max_results_cap: int = 240

    @cached_property
    def request_delay_seconds(self) -> float:
        return 1.0 / self.requests_per_second


settings = YelpSettings()  # type: ignore[call-arg]


async def search(
    point: Point,
    radius_m: int,
    *,
    term: str | None = None,
    offset: int = 0,
    limit: int = settings.page_size,
    client: httpx.AsyncClient,
) -> list[dict[str, Any]]:
    params: dict[str, Any] = {
        "latitude": point.latitude,
        "longitude": point.longitude,
        "radius": radius_m,
        "limit": limit,
        "offset": offset,
    }
    if term:
        params["term"] = term

    headers = {
        "Authorization": f"Bearer {settings.yelp_api_key}",
        "Accept": "application/json",
    }

    response = await client.get(
        settings.base_url,
        params=params,
        headers=headers,
        timeout=30.0,
    )

    if response.is_error:
        raise YelpApiError(
            status_code=response.status_code,
            error_text=response.text,
        )

    payload = response.json()
    businesses = payload.get("businesses", [])
    return businesses if isinstance(businesses, list) else []
