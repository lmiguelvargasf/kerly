import math
from decimal import Decimal
from typing import ClassVar

from advanced_alchemy.base import IdentityAuditBase
from sqlalchemy import Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from backend.apps.geo.types import GeoJSONPolygon, Point


class SearchRegionModel(IdentityAuditBase):
    """All distance measurements are stored in meters."""

    SPACING_RATIO: ClassVar[Decimal] = Decimal("0.75")
    METERS_PER_DEGREE_LAT: ClassVar[Decimal] = Decimal("111320.0")
    GRID_EPSILON: ClassVar[Decimal] = Decimal("1e-12")
    DEG_LAT_PER_M: ClassVar[Decimal] = Decimal("1.0") / METERS_PER_DEGREE_LAT

    __tablename__ = "search_region"

    name: Mapped[str] = mapped_column(String(255), index=True)
    center_latitude: Mapped[Decimal] = mapped_column(Numeric(10, 7))
    center_longitude: Mapped[Decimal] = mapped_column(Numeric(10, 7))
    box_half_width: Mapped[Decimal] = mapped_column(Numeric(10, 3))
    box_half_height: Mapped[Decimal] = mapped_column(Numeric(10, 3))
    search_radius: Mapped[Decimal] = mapped_column(Numeric(10, 3))

    @property
    def deg_lng_per_m(self) -> Decimal:
        lat_scale = max(math.cos(math.radians(float(self.center_latitude))), 0.01)
        result = 1.0 / (float(self.METERS_PER_DEGREE_LAT) * lat_scale)
        return Decimal(str(result))

    @property
    def min_lat(self) -> Decimal:
        return self.center_latitude - self.box_half_height * self.DEG_LAT_PER_M

    @property
    def max_lat(self) -> Decimal:
        return self.center_latitude + self.box_half_height * self.DEG_LAT_PER_M

    @property
    def min_lng(self) -> Decimal:
        return self.center_longitude - self.box_half_width * self.deg_lng_per_m

    @property
    def max_lng(self) -> Decimal:
        return self.center_longitude + self.box_half_width * self.deg_lng_per_m

    @property
    def geojson_polygon(self) -> GeoJSONPolygon:
        min_lat = float(self.min_lat)
        max_lat = float(self.max_lat)
        min_lng = float(self.min_lng)
        max_lng = float(self.max_lng)

        ring_points = [
            Point(latitude=min_lat, longitude=min_lng),
            Point(latitude=min_lat, longitude=max_lng),
            Point(latitude=max_lat, longitude=max_lng),
            Point(latitude=max_lat, longitude=min_lng),
            Point(latitude=min_lat, longitude=min_lng),
        ]
        ring = [point.geojson_position for point in ring_points]

        return {
            "type": "Polygon",
            "coordinates": [ring],
        }

    @property
    def search_points(self) -> list[Point]:
        spacing_m = self.search_radius * self.SPACING_RATIO
        delta_lat = spacing_m * self.DEG_LAT_PER_M
        delta_lng = spacing_m * self.deg_lng_per_m

        points: list[Point] = []
        row = 0
        lat = self.min_lat
        while lat <= self.max_lat + self.GRID_EPSILON:
            offset = delta_lng / 2 if row % 2 == 1 else Decimal("0.0")
            lng = self.min_lng + offset
            while lng <= self.max_lng + self.GRID_EPSILON:
                points.append(Point(latitude=float(lat), longitude=float(lng)))
                lng += delta_lng
            lat += delta_lat
            row += 1

        return points
