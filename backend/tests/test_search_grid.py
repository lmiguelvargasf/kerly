import math
from datetime import UTC, datetime
from decimal import Decimal

import pytest

from backend.apps.geo.models import SearchRegionModel


def _make_region(
    *,
    name: str,
    center_latitude: Decimal,
    center_longitude: Decimal,
    box_half_width: Decimal,
    box_half_height: Decimal,
    search_radius: Decimal,
) -> SearchRegionModel:
    region = SearchRegionModel(
        name=name,
        center_latitude=center_latitude,
        center_longitude=center_longitude,
        box_half_width=box_half_width,
        box_half_height=box_half_height,
        search_radius=search_radius,
    )
    now = datetime.now(UTC)
    region.created_at = now
    region.updated_at = now
    return region


def _group_points_by_lat(
    points: list[tuple[float, float]],
) -> list[list[tuple[float, float]]]:
    rows: list[list[tuple[float, float]]] = []
    for point in points:
        for row in rows:
            if math.isclose(point[0], row[0][0], abs_tol=1e-9):
                row.append(point)
                break
        else:
            rows.append([point])
    return rows


def test_build_search_points_single_point() -> None:
    region = _make_region(
        name="Center Only",
        center_latitude=Decimal("37.0"),
        center_longitude=Decimal("-122.0"),
        box_half_width=Decimal("0.0"),
        box_half_height=Decimal("0.0"),
        search_radius=Decimal("200.0"),
    )

    points = region.search_points

    assert len(points) == 1
    assert points[0].latitude == pytest.approx(float(region.center_latitude))
    assert points[0].longitude == pytest.approx(float(region.center_longitude))


def test_build_search_points_row_offsets_and_counts() -> None:
    region = _make_region(
        name="Grid",
        center_latitude=Decimal("0.0"),
        center_longitude=Decimal("0.0"),
        box_half_width=Decimal("75.0"),
        box_half_height=Decimal("75.0"),
        search_radius=Decimal("100.0"),
    )

    points = region.search_points
    point_coords = [(point.latitude, point.longitude) for point in points]
    rows = _group_points_by_lat(point_coords)

    assert len(rows) == 3

    min_lat = float(region.min_lat)
    max_lat = float(region.max_lat)
    spacing_m = region.search_radius * region.SPACING_RATIO
    delta_lat = float(spacing_m * region.DEG_LAT_PER_M)

    row_lats = sorted([row[0][0] for row in rows])
    assert math.isclose(row_lats[0], min_lat, abs_tol=1e-9)
    assert math.isclose(row_lats[1], min_lat + delta_lat, abs_tol=1e-9)
    assert math.isclose(row_lats[2], max_lat, abs_tol=1e-9)

    min_lng = float(region.min_lng)
    delta_lng = float(spacing_m * region.deg_lng_per_m)

    rows_sorted = sorted(rows, key=lambda row: row[0][0])
    first_row = sorted(rows_sorted[0], key=lambda point: point[1])
    second_row = sorted(rows_sorted[1], key=lambda point: point[1])
    third_row = sorted(rows_sorted[2], key=lambda point: point[1])

    assert len(first_row) == 3
    assert len(second_row) == 2
    assert len(third_row) == 3

    assert math.isclose(first_row[0][1], min_lng, abs_tol=1e-9)
    assert math.isclose(second_row[0][1], min_lng + delta_lng / 2.0, abs_tol=1e-9)


def test_build_search_points_handles_pole_latitude() -> None:
    region = _make_region(
        name="Pole",
        center_latitude=Decimal("90.0"),
        center_longitude=Decimal("0.0"),
        box_half_width=Decimal("50.0"),
        box_half_height=Decimal("50.0"),
        search_radius=Decimal("100.0"),
    )

    points = region.search_points

    assert points
    assert all(
        math.isfinite(point.latitude) and math.isfinite(point.longitude)
        for point in points
    )
