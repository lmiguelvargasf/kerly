from functools import cached_property

from pydantic import field_validator
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    postgres_db: str
    postgres_user: str
    postgres_password: str
    postgres_host: str
    postgres_port: int
    admin_session_secret: str

    cors_allow_origins: list[str]
    cors_allow_origin_regex: str | None = None
    jwt_secret: str
    gemini_api_key: str
    rate_limit_per_minute_anonymous: int = 10
    rate_limit_per_minute_authenticated: int = 100
    rate_limit_per_minute_public_meal_recommendation: int = 120

    celery_broker_url: str | None = None
    celery_result_backend: str | None = None
    celery_timezone: str = "UTC"
    celery_result_expires_seconds: int = 60 * 60  # 1 hour

    @field_validator("cors_allow_origin_regex", mode="before")
    @classmethod
    def normalize_cors_allow_origin_regex(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @cached_property
    def postgres_test_db(self) -> str:
        return f"{self.postgres_db}_test"


settings = Settings()  # type: ignore[call-arg]
