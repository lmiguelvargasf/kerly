import math
from dataclasses import dataclass

from backend.apps.geo.models import SearchRegionModel

from .config import settings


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
    spacing_m = float(search_region.search_radius) * settings.spacing_ratio
    deg_lat_per_m = settings.deg_lat_per_m
    lat_scale = max(math.cos(math.radians(float(search_region.center_latitude))), 0.01)
    deg_lng_per_m = 1.0 / (settings.meters_per_degree_lat * lat_scale)

    delta_lat = spacing_m * deg_lat_per_m
    delta_lng = spacing_m * deg_lng_per_m

    bounds = BoundingBox.from_config(
        search_region,
        deg_lat_per_m=deg_lat_per_m,
        deg_lng_per_m=deg_lng_per_m,
    )

    points: list[Point] = []
    row = 0
    lat = bounds.min_lat
    while lat <= bounds.max_lat + settings.grid_epsilon:
        offset = delta_lng / 2.0 if row % 2 == 1 else 0.0
        lng = bounds.min_lng + offset
        while lng <= bounds.max_lng + settings.grid_epsilon:
            points.append(Point(latitude=lat, longitude=lng))
            lng += delta_lng
        lat += delta_lat
        row += 1

    return points
