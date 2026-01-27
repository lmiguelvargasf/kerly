from dataclasses import dataclass
from typing import TypedDict

type GeoJSONPosition = list[float]
type GeoJSONLinearRing = list[GeoJSONPosition]


@dataclass(frozen=True, slots=True)
class Point:
    latitude: float
    longitude: float

    @property
    def geojson_position(self) -> GeoJSONPosition:
        return [self.longitude, self.latitude]


class GeoJSONPolygon(TypedDict):
    type: str
    coordinates: list[GeoJSONLinearRing]
