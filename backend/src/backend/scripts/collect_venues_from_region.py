"""Fetch and store Yelp venues for a search region.

Usage:
    task backend:yelp:collect-venues -- --search-region-id <REGION_ID> --term <TERM>
    task backend:yelp:collect-venues -- --search-region-id <SEARCH_REGION_ID>

Example:
    task backend:yelp:collect-venues -- --search-region-id 123 --term "restaurants"
    task backend:yelp:collect-venues -- --search-region-id 123
"""

import argparse
import asyncio

from backend.apps.geo.models import SearchRegionModel
from backend.apps.venues.data_feed.yelp.controller import collect_region_venues
from backend.config.alchemy import alchemy_config


async def _run(search_region_id: int, term: str) -> None:
    async with alchemy_config.get_session() as session:
        region = await session.get(SearchRegionModel, search_region_id)
    if region is None:
        msg = f"Search region id '{search_region_id}' was not found."
        raise ValueError(msg)
    await collect_region_venues(term=term, region=region)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Collect Yelp venues for a configured search region."
    )
    parser.add_argument(
        "--search-region-id",
        type=int,
        required=True,
        help="Search region id to ingest.",
    )
    parser.add_argument(
        "--term",
        default="restaurants",
        help="Search term to use with Yelp.",
    )
    args = parser.parse_args()
    asyncio.run(_run(args.search_region_id, args.term))


if __name__ == "__main__":
    main()
