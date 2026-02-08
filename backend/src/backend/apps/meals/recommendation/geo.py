import math
from collections.abc import Iterator

METERS_PER_DEGREE_LAT = 111_320.0
EARTH_RADIUS_M = 6_371_000.0


class BoundingBox:
    def __init__(
        self,
        *,
        min_lat: float,
        max_lat: float,
        min_lng: float,
        max_lng: float,
        lat_delta: float,
        lng_delta: float,
    ) -> None:
        self.min_lat = min_lat
        self.max_lat = max_lat
        self.min_lng = min_lng
        self.max_lng = max_lng
        self.lat_delta = lat_delta
        self.lng_delta = lng_delta

    @property
    def wraps_dateline(self) -> bool:
        return self.min_lng > self.max_lng


def _normalize_longitude(longitude: float) -> float:
    # Keep longitudes in [-180, 180].
    return ((longitude + 180.0) % 360.0) - 180.0


def bounding_box(*, latitude: float, longitude: float, radius_m: float) -> BoundingBox:
    lat_delta = radius_m / METERS_PER_DEGREE_LAT
    lat_scale = max(math.cos(math.radians(latitude)), 0.01)
    lng_delta = radius_m / (METERS_PER_DEGREE_LAT * lat_scale)

    min_lat = max(-90.0, latitude - lat_delta)
    max_lat = min(90.0, latitude + lat_delta)
    min_lng = _normalize_longitude(longitude - lng_delta)
    max_lng = _normalize_longitude(longitude + lng_delta)

    return BoundingBox(
        min_lat=min_lat,
        max_lat=max_lat,
        min_lng=min_lng,
        max_lng=max_lng,
        lat_delta=lat_delta,
        lng_delta=lng_delta,
    )


def has_global_coverage(*, latitude: float, radius_m: float) -> bool:
    box = bounding_box(latitude=latitude, longitude=0.0, radius_m=radius_m)
    return box.lat_delta >= 90.0 and box.lng_delta >= 180.0


def haversine_distance_m(
    *,
    latitude_1: float,
    longitude_1: float,
    latitude_2: float,
    longitude_2: float,
) -> float:
    lat1 = math.radians(latitude_1)
    lng1 = math.radians(longitude_1)
    lat2 = math.radians(latitude_2)
    lng2 = math.radians(longitude_2)

    delta_lat = lat2 - lat1
    delta_lng = lng2 - lng1
    sin_lat = math.sin(delta_lat / 2.0)
    sin_lng = math.sin(delta_lng / 2.0)

    a = sin_lat**2 + math.cos(lat1) * math.cos(lat2) * sin_lng**2
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return EARTH_RADIUS_M * c


def fibonacci_multipliers() -> Iterator[int]:
    current = 1
    next_value = 2
    while True:
        yield current
        current, next_value = next_value, current + next_value
