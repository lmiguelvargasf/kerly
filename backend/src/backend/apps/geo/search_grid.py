import math
from dataclasses import dataclass

from backend.apps.geo.models import SearchRegionModel

SPACING_RATIO = 0.75
METERS_PER_DEGREE_LAT = 111_320.0
GRID_EPSILON = 1e-12
DEG_LAT_PER_M = 1.0 / METERS_PER_DEGREE_LAT


@dataclass(frozen=True, slots=True)
class Point:
    latitude: float
    longitude: float


@dataclass(frozen=True, slots=True)
class BoundingBox:
    min_lat: float
    max_lat: float
    min_lng: float
    max_lng: float

    @classmethod
    def from_config(
        cls,
        config: SearchRegionModel,
        *,
        deg_lat_per_m: float,
        deg_lng_per_m: float,
    ) -> BoundingBox:
        return cls(
            min_lat=float(config.center_latitude)
            - float(config.box_half_height) * deg_lat_per_m,
            max_lat=float(config.center_latitude)
            + float(config.box_half_height) * deg_lat_per_m,
            min_lng=float(config.center_longitude)
            - float(config.box_half_width) * deg_lng_per_m,
            max_lng=float(config.center_longitude)
            + float(config.box_half_width) * deg_lng_per_m,
        )


def build_search_points(search_region: SearchRegionModel) -> list[Point]:
    spacing_m = float(search_region.search_radius) * SPACING_RATIO
    lat_scale = max(math.cos(math.radians(float(search_region.center_latitude))), 0.01)
    deg_lng_per_m = 1.0 / (METERS_PER_DEGREE_LAT * lat_scale)

    delta_lat = spacing_m * DEG_LAT_PER_M
    delta_lng = spacing_m * deg_lng_per_m

    bounds = BoundingBox.from_config(
        search_region,
        deg_lat_per_m=DEG_LAT_PER_M,
        deg_lng_per_m=deg_lng_per_m,
    )

    points: list[Point] = []
    row = 0
    lat = bounds.min_lat
    while lat <= bounds.max_lat + GRID_EPSILON:
        offset = delta_lng / 2.0 if row % 2 == 1 else 0.0
        lng = bounds.min_lng + offset
        while lng <= bounds.max_lng + GRID_EPSILON:
            points.append(Point(latitude=lat, longitude=lng))
            lng += delta_lng
        lat += delta_lat
        row += 1

    return points
