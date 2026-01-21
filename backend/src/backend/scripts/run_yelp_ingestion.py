import asyncio

from backend.apps.venues.ingestion.controller import run_ingestion


async def main() -> None:
    await run_ingestion(term="restaurants")


if __name__ == "__main__":
    asyncio.run(main())
