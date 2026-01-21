from collections.abc import Iterable
from typing import Any

import httpx
from advanced_alchemy.exceptions import DuplicateKeyError
from loguru import logger

from backend.apps.venues.models import VenueCategory
from backend.apps.venues.services import VenueService
from backend.config.alchemy import alchemy_config

from .config import (
    BASE_RADIUS_M,
    MAX_RESULTS_CAP,
    PAGE_SIZE,
    build_search_points,
)
from .errors import ApiError
from .yelp_client import search_yelp


async def run_ingestion(
    *,
    term: str | None = None,
) -> None:
    points = build_search_points()

    async with alchemy_config.get_session() as session:
        service = VenueService(session)
        async with httpx.AsyncClient() as client:
            for latitude, longitude in points:
                await _ingest_point(
                    latitude,
                    longitude,
                    service,
                    client,
                    term=term,
                )


async def _ingest_point(
    latitude: float,
    longitude: float,
    service: VenueService,
    client: httpx.AsyncClient,
    *,
    term: str | None,
) -> None:
    offset = 0
    while True:
        try:
            results = await search_yelp(
                latitude,
                longitude,
                BASE_RADIUS_M,
                term=term,
                offset=offset,
                client=client,
            )
        except ApiError as exc:
            logger.warning(
                "Yelp API call failed lat=%s lng=%s status=%s error=%s",
                latitude,
                longitude,
                exc.status_code,
                exc,
            )
            return
        except httpx.RequestError as exc:
            logger.warning(
                "Yelp API call failed lat=%s lng=%s error=%s",
                latitude,
                longitude,
                exc,
            )
            return

        if not results:
            return
        await _save_businesses(service, results)

        if len(results) < PAGE_SIZE:
            return

        offset += len(results)
        if offset >= MAX_RESULTS_CAP:
            return


async def _save_businesses(
    service: VenueService,
    businesses: Iterable[dict[str, Any]],
) -> None:
    for business in businesses:
        mapped = _map_business_to_values(business)
        if mapped is None:
            continue
        try:
            await service.create(mapped, auto_commit=True)
        except DuplicateKeyError:
            continue


def _map_business_to_values(business: dict[str, Any]) -> dict[str, Any] | None:
    business_id = business.get("id")
    name = business.get("name")
    if not business_id or not name:
        return None

    coordinates = business.get("coordinates") or {}
    location = business.get("location") or {}
    attributes = business.get("attributes") or {}
    hours = business.get("business_hours")
    if hours is None:
        hours = business.get("hours")
    if not isinstance(hours, list):
        hours = None

    return {
        "yelp_id": business_id,
        "name": name,
        "image_url": business.get("image_url"),
        "yelp_url": business.get("url"),
        "menu_url": attributes.get("menu_url"),
        "category": VenueCategory.restaurant,
        "review_count": business.get("review_count"),
        "rating": business.get("rating"),
        "price": business.get("price"),
        "phone": business.get("phone") or business.get("display_phone"),
        "latitude": coordinates.get("latitude"),
        "longitude": coordinates.get("longitude"),
        "address1": location.get("address1"),
        "address2": location.get("address2"),
        "address3": location.get("address3"),
        "city": location.get("city"),
        "zip_code": location.get("zip_code"),
        "state": location.get("state"),
        "country": location.get("country"),
        "business_hours": hours,
    }
