import math
from dataclasses import dataclass
from decimal import Decimal
from typing import ClassVar

from advanced_alchemy.base import IdentityAuditBase
from sqlalchemy import Numeric, String
from sqlalchemy.orm import Mapped, mapped_column


@dataclass(frozen=True, slots=True)
class Point:
    latitude: float
    longitude: float


class SearchRegionModel(IdentityAuditBase):
    """All distance measurements are stored in meters."""

    SPACING_RATIO: ClassVar[float] = 0.75
    METERS_PER_DEGREE_LAT: ClassVar[float] = 111_320.0
    GRID_EPSILON: ClassVar[float] = 1e-12
    DEG_LAT_PER_M: ClassVar[float] = 1.0 / METERS_PER_DEGREE_LAT

    __tablename__ = "search_region"

    name: Mapped[str] = mapped_column(String(255), index=True)
    center_latitude: Mapped[Decimal] = mapped_column(Numeric(10, 7))
    center_longitude: Mapped[Decimal] = mapped_column(Numeric(10, 7))
    box_half_width: Mapped[Decimal] = mapped_column(Numeric(10, 3))
    box_half_height: Mapped[Decimal] = mapped_column(Numeric(10, 3))
    search_radius: Mapped[Decimal] = mapped_column(Numeric(10, 3))

    @property
    def deg_lng_per_m(self) -> float:
        lat_scale = max(math.cos(math.radians(float(self.center_latitude))), 0.01)
        return 1.0 / (self.METERS_PER_DEGREE_LAT * lat_scale)

    @property
    def min_lat(self) -> float:
        return (
            float(self.center_latitude)
            - float(self.box_half_height) * self.DEG_LAT_PER_M
        )

    @property
    def max_lat(self) -> float:
        return (
            float(self.center_latitude)
            + float(self.box_half_height) * self.DEG_LAT_PER_M
        )

    @property
    def min_lng(self) -> float:
        return float(self.center_longitude) - float(self.box_half_width) * (
            self.deg_lng_per_m
        )

    @property
    def max_lng(self) -> float:
        return float(self.center_longitude) + float(self.box_half_width) * (
            self.deg_lng_per_m
        )

    def build_search_points(self) -> list[Point]:
        spacing_m = float(self.search_radius) * self.SPACING_RATIO
        delta_lat = spacing_m * self.DEG_LAT_PER_M
        delta_lng = spacing_m * self.deg_lng_per_m

        points: list[Point] = []
        row = 0
        lat = self.min_lat
        while lat <= self.max_lat + self.GRID_EPSILON:
            offset = delta_lng / 2.0 if row % 2 == 1 else 0.0
            lng = self.min_lng + offset
            while lng <= self.max_lng + self.GRID_EPSILON:
                points.append(Point(latitude=lat, longitude=lng))
                lng += delta_lng
            lat += delta_lat
            row += 1

        return points
