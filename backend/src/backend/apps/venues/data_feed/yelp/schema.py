from pydantic import BaseModel, field_validator

from backend.apps.venues.models import VenueCategory


class EmptyRequiredFieldError(ValueError):
    def __init__(self) -> None:
        super().__init__("Value cannot be empty.")


class VenueIngestionPayload(BaseModel):
    yelp_id: str
    name: str
    category: VenueCategory
    image_url: str | None = None
    yelp_url: str | None = None
    menu_url: str | None = None
    review_count: int | None = None
    rating: float | None = None
    price: str | None = None
    phone: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    address1: str | None = None
    address2: str | None = None
    address3: str | None = None
    city: str | None = None
    zip_code: str | None = None
    state: str | None = None
    country: str | None = None
    business_hours: list[dict[str, object]] | None = None
    raw_yelp: dict[str, object] | None = None

    @field_validator("yelp_id", "name")
    @classmethod
    def _strip_required(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise EmptyRequiredFieldError
        return cleaned
