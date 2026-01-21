import argparse
import asyncio

from backend.apps.venues.ingestion.config import NEIGHBORHOODS
from backend.apps.venues.ingestion.controller import run_ingestion


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run Yelp ingestion for a configured neighborhood."
    )
    parser.add_argument(
        "--neighborhood",
        choices=sorted(NEIGHBORHOODS),
        required=True,
        help="Neighborhood key to ingest.",
    )
    parser.add_argument(
        "--term",
        default="restaurants",
        help="Search term to use with Yelp.",
    )
    args = parser.parse_args()
    asyncio.run(run_ingestion(term=args.term, neighborhood=args.neighborhood))


if __name__ == "__main__":
    main()
