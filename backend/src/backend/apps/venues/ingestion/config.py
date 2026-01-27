from functools import cached_property

from pydantic_settings import BaseSettings


class IngestionSettings(BaseSettings):
    base_radius_m: int = 200
    spacing_ratio: float = 0.75
    meters_per_degree_lat: float = 111_320.0
    grid_epsilon: float = 1e-12

    @cached_property
    def deg_lat_per_m(self) -> float:
        return 1.0 / self.meters_per_degree_lat


settings = IngestionSettings()
