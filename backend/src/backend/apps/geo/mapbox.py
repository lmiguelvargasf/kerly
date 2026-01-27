from pydantic_settings import BaseSettings


class MapboxSettings(BaseSettings):
    mapboxgl_access_token: str


settings = MapboxSettings()  # type: ignore[call-arg]
