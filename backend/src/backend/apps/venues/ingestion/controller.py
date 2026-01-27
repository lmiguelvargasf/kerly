import asyncio
from collections.abc import Iterable
from typing import Any

import httpx
from loguru import logger
from pydantic import ValidationError
from sqlalchemy.dialects.postgresql import insert

from backend.apps.geo.ingestion.search_grid import build_search_points
from backend.apps.geo.models import SearchRegionModel
from backend.apps.venues.models import VenueCategory, VenueModel
from backend.apps.venues.services import VenueService
from backend.config.alchemy import alchemy_config

from .config import settings as ingestion_settings
from .errors import YelpApiError
from .schema import VenueIngestionPayload
from .yelp_client import search
from .yelp_client import settings as yelp_settings


async def run_ingestion(
    *,
    term: str | None = None,
    region: SearchRegionModel,
) -> None:
    points = build_search_points(region)
    logger.info(
        "Starting Yelp ingestion region_id={} name={} points={} term={}",
        region.id,
        region.name,
        len(points),
        term,
    )

    async with (
        alchemy_config.get_session() as session,
        httpx.AsyncClient() as client,
    ):
        service = VenueService(session)
        for point in points:
            logger.info(
                "Ingesting point lat={} lng={}",
                point.latitude,
                point.longitude,
            )
            offset = 0
            collected: list[dict[str, Any]] = []
            while True:
                remaining = yelp_settings.max_results_cap - offset
                if remaining <= 0:
                    break
                limit = min(yelp_settings.page_size, remaining)
                await asyncio.sleep(yelp_settings.request_delay_seconds)
                try:
                    results = await search(
                        point,
                        ingestion_settings.base_radius_m,
                        term=term,
                        offset=offset,
                        limit=limit,
                        client=client,
                    )
                except YelpApiError as exc:
                    logger.warning(
                        "Yelp API call failed lat={} lng={} status={} error={}",
                        point.latitude,
                        point.longitude,
                        exc.status_code,
                        exc,
                    )
                    break
                except httpx.RequestError as exc:
                    logger.warning(
                        "Yelp API call failed lat={} lng={} error={}",
                        point.latitude,
                        point.longitude,
                        exc,
                    )
                    break

                if not results:
                    break
                collected.extend(results)

                if len(results) < yelp_settings.page_size:
                    break

                offset += len(results)
                if offset >= yelp_settings.max_results_cap:
                    break

            if not collected:
                continue
            created, duplicates = await _save_businesses(service, collected)
            logger.info(
                "Saved businesses lat={} lng={} returned={} created={} duplicates={}",
                point.latitude,
                point.longitude,
                len(collected),
                created,
                duplicates,
            )


async def _save_businesses(
    service: VenueService,
    businesses: Iterable[dict[str, Any]],
) -> tuple[int, int]:
    payloads: list[dict[str, Any]] = []
    for business in businesses:
        payload = _build_payload(business)
        if payload is None:
            continue
        payloads.append(payload.model_dump())

    if not payloads:
        return 0, 0

    statement = (
        insert(VenueModel)
        .values(payloads)
        .on_conflict_do_nothing(index_elements=[VenueModel.yelp_id])
        .returning(VenueModel.id)
    )
    result = await service.repository.session.execute(statement)
    created_ids = list(result.scalars())
    await service.repository.session.commit()
    created = len(created_ids)
    duplicates = len(payloads) - created
    return created, duplicates


def _build_payload(business: dict[str, Any]) -> VenueIngestionPayload | None:
    try:
        business_id = business["id"]
        name = business["name"]
        coordinates = business["coordinates"]
        location = business["location"]
        mapped = {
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
        return VenueIngestionPayload.model_validate(mapped)
    except ValidationError as exc:
        business_id = business.get("id", "unknown")
        logger.warning("Skipping invalid business id={} error={}", business_id, exc)
    return None
