import asyncio
from collections.abc import Iterable
from typing import Any

import httpx
from loguru import logger
from pydantic import ValidationError
from sqlalchemy.dialects.postgresql import insert

from backend.apps.geo.models import SearchRegionModel
from backend.apps.geo.types import Point
from backend.apps.venues.models import VenueCategory, VenueModel
from backend.apps.venues.services import VenueService
from backend.config.alchemy import alchemy_config

from .errors import YelpApiError
from .schema import VenuePayload
from .yelp_client import search
from .yelp_client import settings as yelp_settings


async def collect_region_venues(
    *,
    term: str | None = None,
    region: SearchRegionModel,
) -> None:
    points = region.search_points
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
        total_created = 0
        for point in points:
            created = await _process_point(
                service=service,
                client=client,
                point=point,
                search_radius=int(region.search_radius),
                term=term,
            )
            total_created += created
        logger.info(
            "Completed Yelp ingestion region_id={} name={} created={}",
            region.id,
            region.name,
            total_created,
        )


async def _process_point(
    *,
    service: VenueService,
    client: httpx.AsyncClient,
    point: Point,
    search_radius: int,
    term: str | None,
) -> int:
    logger.info(
        "Ingesting point lat={} lng={}",
        point.latitude,
        point.longitude,
    )
    offset = 0
    total_cap = yelp_settings.max_results_cap
    collected: list[dict[str, Any]] = []
    while offset < total_cap:
        limit = min(yelp_settings.page_size, total_cap - offset)
        page = await _fetch_page(
            point=point,
            search_radius=search_radius,
            term=term,
            offset=offset,
            limit=limit,
            client=client,
        )
        if page is None:
            break
        results, total = page
        if total > 0 and total_cap == yelp_settings.max_results_cap:
            total_cap = min(total, yelp_settings.max_results_cap)

        if not results:
            break
        collected.extend(results)
        offset += len(results)
        if len(results) < limit:
            break

    if not collected:
        return 0
    created, duplicates = await _save_businesses(service, collected)
    logger.info(
        "Saved businesses lat={} lng={} returned={} created={} duplicates={}",
        point.latitude,
        point.longitude,
        len(collected),
        created,
        duplicates,
    )
    return created


async def _fetch_page(
    *,
    point: Point,
    search_radius: int,
    term: str | None,
    offset: int,
    limit: int,
    client: httpx.AsyncClient,
) -> tuple[list[dict[str, Any]], int] | None:
    await asyncio.sleep(yelp_settings.request_delay_seconds)
    try:
        return await search(
            point,
            search_radius,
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
    except httpx.RequestError as exc:
        logger.warning(
            "Yelp API call failed lat={} lng={} error={}",
            point.latitude,
            point.longitude,
            exc,
        )
    return None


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


def _build_payload(business: dict[str, Any]) -> VenuePayload | None:
    coordinates = business["coordinates"]
    location = business["location"]
    try:
        return VenuePayload(
            yelp_id=business["id"],
            name=business["name"],
            image_url=business["image_url"],
            yelp_url=business["url"],
            menu_url=business["attributes"].get("menu_url"),
            category=VenueCategory.RESTAURANT,
            review_count=business["review_count"],
            rating=business["rating"],
            price=business.get("price"),
            phone=business["phone"],
            latitude=coordinates["latitude"],
            longitude=coordinates["longitude"],
            address1=location.get("address1"),
            address2=location.get("address2"),
            address3=location.get("address3"),
            city=location.get("city"),
            zip_code=location.get("zip_code"),
            state=location.get("state"),
            country=location.get("country"),
            business_hours=business["business_hours"],
            raw_yelp=business,
        )
    except ValidationError as exc:
        business_id = business.get("id", "unknown")
        logger.warning("Skipping invalid business id={} error={}", business_id, exc)
    return None
