from dataclasses import dataclass
from functools import cached_property

from pydantic_settings import BaseSettings


@dataclass(frozen=True)
class NeighborhoodConfig:
    center_lat: float
    center_lng: float
    box_half_width_m: float
    box_half_height_m: float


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
    "russian_hill": NeighborhoodConfig(
        center_lat=37.79945,
        center_lng=-122.41350,
        box_half_width_m=922.6,
        box_half_height_m=828.4,
    ),
    "nob_hill": NeighborhoodConfig(
        center_lat=37.7946,
        center_lng=-122.4155,
        box_half_width_m=790.8,
        box_half_height_m=444.8,
    ),
    "potrero_hill": NeighborhoodConfig(
        center_lat=37.7577,
        center_lng=-122.4020,
        box_half_width_m=703.3,
        box_half_height_m=978.5,
    ),
}


class IngestionSettings(BaseSettings):
    base_radius_m: int = 200
    spacing_ratio: float = 0.75
    meters_per_degree_lat: float = 111_320.0
    grid_epsilon: float = 1e-12

    @cached_property
    def deg_lat_per_m(self) -> float:
        return 1.0 / self.meters_per_degree_lat


settings = IngestionSettings()
