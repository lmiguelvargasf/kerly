import math

from .config import NEIGHBORHOODS, NeighborhoodConfig, settings


class UnknownNeighborhoodError(ValueError):
    def __init__(self, neighborhood: str) -> None:
        choices_list = ", ".join(sorted(NEIGHBORHOODS))
        message = (
            f"Unknown neighborhood '{neighborhood}'. Choose one of: {choices_list}."
        )
        super().__init__(message)


def get_neighborhood_config(neighborhood: str) -> NeighborhoodConfig:
    try:
        return NEIGHBORHOODS[neighborhood]
    except KeyError as exc:
        raise UnknownNeighborhoodError(neighborhood) from exc


def build_search_points(neighborhood: str) -> tuple[tuple[float, float], ...]:
    config = get_neighborhood_config(neighborhood)
    spacing_m = settings.base_radius_m * settings.spacing_ratio
    deg_lat_per_m = 1.0 / settings.meters_per_degree_lat
    lat_scale = max(math.cos(math.radians(config.center_lat)), 0.01)
    deg_lng_per_m = 1.0 / (settings.meters_per_degree_lat * lat_scale)

    delta_lat = spacing_m * deg_lat_per_m
    delta_lng = spacing_m * deg_lng_per_m

    min_lat = config.center_lat - config.box_half_height_m * deg_lat_per_m
    max_lat = config.center_lat + config.box_half_height_m * deg_lat_per_m
    min_lng = config.center_lng - config.box_half_width_m * deg_lng_per_m
    max_lng = config.center_lng + config.box_half_width_m * deg_lng_per_m

    points: list[tuple[float, float]] = []
    row = 0
    lat = min_lat
    while lat <= max_lat + settings.grid_epsilon:
        offset = delta_lng / 2.0 if row % 2 == 1 else 0.0
        lng = min_lng + offset
        while lng <= max_lng + settings.grid_epsilon:
            points.append((lat, lng))
            lng += delta_lng
        lat += delta_lat
        row += 1

    return tuple(points)
