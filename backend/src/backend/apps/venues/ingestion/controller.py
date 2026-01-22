import asyncio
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
    REQUEST_DELAY_SECONDS,
    build_search_points,
)
from .errors import ApiError
from .yelp_client import search_yelp


async def run_ingestion(
    *,
    term: str | None = None,
    neighborhood: str,
) -> None:
    points = build_search_points(neighborhood=neighborhood)
    logger.info(
        "Starting Yelp ingestion neighborhood={} points={} term={}",
        neighborhood,
        len(points),
        term,
    )

    async with alchemy_config.get_session() as session:
        service = VenueService(session)
        async with httpx.AsyncClient() as client:
            for latitude, longitude in points:
                logger.info("Ingesting point lat={} lng={}", latitude, longitude)
                offset = 0
                while True:
                    await asyncio.sleep(REQUEST_DELAY_SECONDS)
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
                            "Yelp API call failed lat={} lng={} status={} error={}",
                            latitude,
                            longitude,
                            exc.status_code,
                            exc,
                        )
                        break
                    except httpx.RequestError as exc:
                        logger.warning(
                            "Yelp API call failed lat={} lng={} error={}",
                            latitude,
                            longitude,
                            exc,
                        )
                        break

                    if not results:
                        break
                    created, duplicates = await _save_businesses(service, results)
                    logger.info(
                        "Saved businesses lat={} lng={} offset={} "
                        "returned={} created={} duplicates={}",
                        latitude,
                        longitude,
                        offset,
                        len(results),
                        created,
                        duplicates,
                    )

                    if len(results) < PAGE_SIZE:
                        break

                    offset += len(results)
                    if offset >= MAX_RESULTS_CAP:
                        break


async def _save_businesses(
    service: VenueService,
    businesses: Iterable[dict[str, Any]],
) -> tuple[int, int]:
    created = 0
    duplicates = 0
    for business in businesses:
        mapped = _map_business_to_values(business)

        try:
            await service.create(mapped, auto_commit=True)
            created += 1
        except DuplicateKeyError:
            await service.repository.session.rollback()
            duplicates += 1
    return created, duplicates


def _map_business_to_values(business: dict[str, Any]) -> dict[str, Any]:
    business_id = business["id"]
    name = business["name"]
    coordinates = business["coordinates"]
    location = business["location"]
    return {
        "yelp_id": business_id,
        "name": name,
        "image_url": business.get("image_url"),
        "yelp_url": business.get("url"),
        "menu_url": business["attributes"].get("menu_url", ""),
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
        "business_hours": business["business_hours"],
        "raw_yelp": business,
    }
