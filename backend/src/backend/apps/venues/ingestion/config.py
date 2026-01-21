import math

from backend.config.base import settings

CENTER_LAT = 37.7879
CENTER_LNG = -122.4074
BOX_HALF_WIDTH_M = 600.0
BOX_HALF_HEIGHT_M = 600.0
BASE_RADIUS_M = 200
SPACING_RATIO = 0.75
METERS_PER_DEGREE_LAT = 111_320.0
GRID_EPSILON = 1e-12

# Derived grid values based on the fixed center/box settings above.
SPACING_M = BASE_RADIUS_M * SPACING_RATIO
DEG_LAT_PER_M = 1.0 / METERS_PER_DEGREE_LAT
LAT_SCALE = max(math.cos(math.radians(CENTER_LAT)), 0.01)
DEG_LNG_PER_M = 1.0 / (METERS_PER_DEGREE_LAT * LAT_SCALE)

BASE_URL = "https://api.yelp.com/v3/businesses/search"
PAGE_SIZE = 50
MAX_RESULTS_CAP = 240
YELP_API_KEY = settings.yelp_api_key


def build_search_points() -> tuple[tuple[float, float], ...]:
    delta_lat = SPACING_M * DEG_LAT_PER_M
    delta_lng = SPACING_M * DEG_LNG_PER_M

    min_lat = CENTER_LAT - BOX_HALF_HEIGHT_M * DEG_LAT_PER_M
    max_lat = CENTER_LAT + BOX_HALF_HEIGHT_M * DEG_LAT_PER_M
    min_lng = CENTER_LNG - BOX_HALF_WIDTH_M * DEG_LNG_PER_M
    max_lng = CENTER_LNG + BOX_HALF_WIDTH_M * DEG_LNG_PER_M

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
