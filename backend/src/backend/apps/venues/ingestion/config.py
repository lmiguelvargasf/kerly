from pydantic_settings import BaseSettings


class IngestionSettings(BaseSettings):
    base_radius_m: int = 200


settings = IngestionSettings()
