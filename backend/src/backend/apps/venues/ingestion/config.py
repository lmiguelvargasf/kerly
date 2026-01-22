import math
from dataclasses import dataclass


@dataclass(frozen=True)
class NeighborhoodConfig:
    center_lat: float
    center_lng: float
    box_half_width_m: float
    box_half_height_m: float


class UnknownNeighborhoodError(ValueError):
    def __init__(self, neighborhood: str) -> None:
        choices_list = ", ".join(sorted(NEIGHBORHOODS))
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
    "mission": NeighborhoodConfig(
        center_lat=37.75925,
        center_lng=-122.41735,
        box_half_width_m=1261.5,
        box_half_height_m=1150.9,
    ),
    "north_beach": NeighborhoodConfig(
        center_lat=37.80095,
        center_lng=-122.41025,
        box_half_width_m=900.6,
        box_half_height_m=661.6,
    ),
    "hayes_valley": NeighborhoodConfig(
        center_lat=37.7749,
        center_lng=-122.4295,
        box_half_width_m=731.2,
        box_half_height_m=600.1,
    ),
    "haight_ashbury": NeighborhoodConfig(
        center_lat=37.7695,
        center_lng=-122.4470,
        box_half_width_m=527.4,
        box_half_height_m=444.8,
    ),
    "fishermans_wharf": NeighborhoodConfig(
        center_lat=37.80745,
        center_lng=-122.41250,
        box_half_width_m=1010.0,
        box_half_height_m=383.0,
    ),
    "marina_district": NeighborhoodConfig(
        center_lat=37.80295,
        center_lng=-122.43525,
        box_half_width_m=1076.3,
        box_half_height_m=439.2,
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
        raise UnknownNeighborhoodError(neighborhood) from exc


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
