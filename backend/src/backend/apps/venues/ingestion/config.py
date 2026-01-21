import math
from collections.abc import Iterable
from dataclasses import dataclass


@dataclass(frozen=True)
class NeighborhoodConfig:
    center_lat: float
    center_lng: float
    box_half_width_m: float
    box_half_height_m: float


class UnknownNeighborhoodError(ValueError):
    def __init__(self, neighborhood: str, choices: Iterable[str]) -> None:
        choices_list = ", ".join(sorted(choices))
        message = (
            f"Unknown neighborhood '{neighborhood}'. Choose one of: {choices_list}."
        )
        super().__init__(message)


NEIGHBORHOODS: dict[str, NeighborhoodConfig] = {
    "union_square": NeighborhoodConfig(
        center_lat=37.7879,
        center_lng=-122.4074,
        box_half_width_m=600.0,
        box_half_height_m=600.0,
    ),
    "fidi": NeighborhoodConfig(
        center_lat=37.79184,
        center_lng=-122.396446,
        box_half_width_m=800.0,
        box_half_height_m=800.0,
    ),
}
BASE_RADIUS_M = 200
SPACING_RATIO = 0.75
METERS_PER_DEGREE_LAT = 111_320.0
GRID_EPSILON = 1e-12

BASE_URL = "https://api.yelp.com/v3/businesses/search"
PAGE_SIZE = 50
REQUESTS_PER_SECOND = 5
REQUEST_DELAY_SECONDS = 1.0 / REQUESTS_PER_SECOND
MAX_RESULTS_CAP = 240


def get_neighborhood_config(neighborhood: str) -> NeighborhoodConfig:
    try:
        return NEIGHBORHOODS[neighborhood]
    except KeyError as exc:
        raise UnknownNeighborhoodError(neighborhood, NEIGHBORHOODS) from exc


def build_search_points(neighborhood: str) -> tuple[tuple[float, float], ...]:
    config = get_neighborhood_config(neighborhood)
    spacing_m = BASE_RADIUS_M * SPACING_RATIO
    deg_lat_per_m = 1.0 / METERS_PER_DEGREE_LAT
    lat_scale = max(math.cos(math.radians(config.center_lat)), 0.01)
    deg_lng_per_m = 1.0 / (METERS_PER_DEGREE_LAT * lat_scale)

    delta_lat = spacing_m * deg_lat_per_m
    delta_lng = spacing_m * deg_lng_per_m

    min_lat = config.center_lat - config.box_half_height_m * deg_lat_per_m
    max_lat = config.center_lat + config.box_half_height_m * deg_lat_per_m
    min_lng = config.center_lng - config.box_half_width_m * deg_lng_per_m
    max_lng = config.center_lng + config.box_half_width_m * deg_lng_per_m

    points: list[tuple[float, float]] = []
    row = 0
    lat = min_lat
    while lat <= max_lat + GRID_EPSILON:
        offset = delta_lng / 2.0 if row % 2 == 1 else 0.0
        lng = min_lng + offset
        while lng <= max_lng + GRID_EPSILON:
            points.append((lat, lng))
            lng += delta_lng
        lat += delta_lat
        row += 1

    return tuple(points)
