from typing import Any

import httpx

from backend.config.base import settings as app_settings

from .config import settings as ingestion_settings
from .errors import YelpApiError


async def search_yelp(
    latitude: float,
    longitude: float,
    radius_m: int,
    *,
    term: str | None = None,
    offset: int = 0,
    limit: int = ingestion_settings.page_size,
    client: httpx.AsyncClient,
) -> list[dict[str, Any]]:
    params: dict[str, Any] = {
        "latitude": latitude,
        "longitude": longitude,
        "radius": radius_m,
        "limit": limit,
        "offset": offset,
    }
    if term:
        params["term"] = term

    headers = {
        "Authorization": f"Bearer {app_settings.yelp_api_key}",
        "Accept": "application/json",
    }

    response = await client.get(
        ingestion_settings.base_url,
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
