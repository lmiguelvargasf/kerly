from decimal import Decimal

from backend.apps.geo.models import SearchRegionModel


async def test_search_region_model_create_and_get(db_sessionmaker) -> None:
    async with db_sessionmaker() as session:
        region = SearchRegionModel(
            name="Union Square",
            center_latitude=Decimal("37.7749000"),
            center_longitude=Decimal("-122.4194000"),
            box_half_width=Decimal("600.000"),
            box_half_height=Decimal("500.000"),
            search_radius=Decimal("200.000"),
        )
        session.add(region)
        await session.commit()
        region_id = region.id

    async with db_sessionmaker() as session:
        fetched = await session.get(SearchRegionModel, region_id)

    assert fetched is not None
    assert fetched.id == region_id
    assert fetched.name == "Union Square"
    assert fetched.center_latitude == Decimal("37.7749000")
    assert fetched.center_longitude == Decimal("-122.4194000")
    assert fetched.box_half_width == Decimal("600.000")
    assert fetched.box_half_height == Decimal("500.000")
    assert fetched.search_radius == Decimal("200.000")
