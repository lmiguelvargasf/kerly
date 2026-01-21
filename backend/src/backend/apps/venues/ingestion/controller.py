import httpx
from loguru import logger

from .config import (
    BASE_RADIUS_M,
    MAX_RESULTS_CAP,
    PAGE_SIZE,
    build_search_points,
)
from .errors import ApiError
from .store import VenueStore
from .yelp_client import search_yelp


async def run_ingestion(
    *,
    term: str | None = None,
) -> None:
    points = build_search_points()
    store = VenueStore()

    async with httpx.AsyncClient() as client:
        for latitude, longitude in points:
            await _ingest_point(
                latitude,
                longitude,
                store,
                client,
                term=term,
            )


async def _ingest_point(
    latitude: float,
    longitude: float,
    store: VenueStore,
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
        await store.save(results)

        if len(results) < PAGE_SIZE:
            return

        offset += len(results)
        if offset >= MAX_RESULTS_CAP:
            return
