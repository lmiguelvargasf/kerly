import math
from dataclasses import dataclass

from .config import NEIGHBORHOODS, NeighborhoodConfig, settings
from .errors import UnknownNeighborhoodError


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
        config: NeighborhoodConfig,
        *,
        deg_lat_per_m: float,
        deg_lng_per_m: float,
    ) -> BoundingBox:
        return cls(
            min_lat=config.center_lat - config.box_half_height_m * deg_lat_per_m,
            max_lat=config.center_lat + config.box_half_height_m * deg_lat_per_m,
            min_lng=config.center_lng - config.box_half_width_m * deg_lng_per_m,
            max_lng=config.center_lng + config.box_half_width_m * deg_lng_per_m,
        )


def get_neighborhood_config(neighborhood: str) -> NeighborhoodConfig:
    try:
        return NEIGHBORHOODS[neighborhood]
    except KeyError as exc:
        raise UnknownNeighborhoodError(
            neighborhood,
            choices=tuple(sorted(NEIGHBORHOODS)),
        ) from exc


def build_search_points(neighborhood: str) -> list[Point]:
    config = get_neighborhood_config(neighborhood)
    spacing_m = settings.base_radius_m * settings.spacing_ratio
    deg_lat_per_m = settings.deg_lat_per_m
    lat_scale = max(math.cos(math.radians(config.center_lat)), 0.01)
    deg_lng_per_m = 1.0 / (settings.meters_per_degree_lat * lat_scale)

    delta_lat = spacing_m * deg_lat_per_m
    delta_lng = spacing_m * deg_lng_per_m

    bounds = BoundingBox.from_config(
        config,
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
