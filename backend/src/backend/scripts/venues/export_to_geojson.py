"""Export venues to a GeoJSON FeatureCollection.

Usage:
    task backend:venues:geojson -- --output <FILE> --limit <N>
    task backend:venues:geojson -- --output <FILE>

Example:
    task backend:venues:geojson -- --output geo.json --limit 1000
    task backend:venues:geojson -- --output geo.json
"""

import argparse
import asyncio
import json
from pathlib import Path

from sqlalchemy import select

from backend.apps.venues.models import VenueModel
from backend.config.alchemy import alchemy_config


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Export venues to a GeoJSON FeatureCollection."
    )
    parser.add_argument(
        "--output",
        default="geo.json",
        help="Path for the output GeoJSON file.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Maximum number of venues to export (default: all).",
    )
    return parser.parse_args()


async def _build_geojson(*, limit: int | None) -> dict[str, object]:
    async with alchemy_config.get_session() as session:
        statement = select(VenueModel)
        if limit is not None:
            statement = statement.limit(limit)
        result = await session.scalars(statement)
        features: list[dict[str, object]] = []
        for venue in result:
            features.append(
                {
                    "type": "Feature",
                    "properties": {
                        "name": venue.name,
                        "yelp_id": venue.yelp_id,
                    },
                    "geometry": {
                        "type": "Point",
                        "coordinates": [venue.longitude, venue.latitude],
                    },
                }
            )
    return {"type": "FeatureCollection", "features": features}


def _write_geojson(*, geojson: dict[str, object], output_path: Path) -> None:
    output_path.write_text(json.dumps(geojson, indent=2) + "\n", encoding="utf-8")


def main() -> None:
    args = _parse_args()
    geojson = asyncio.run(_build_geojson(limit=args.limit))
    _write_geojson(geojson=geojson, output_path=Path(args.output))


if __name__ == "__main__":
    main()
