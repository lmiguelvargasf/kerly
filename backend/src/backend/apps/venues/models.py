from enum import StrEnum, auto

from advanced_alchemy.base import IdentityAuditBase
from sqlalchemy import JSON, Float, Integer, String
from sqlalchemy import Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column

from backend.apps.mixins import SoftDeleteMixin


class VenueCategory(StrEnum):
    restaurant = auto()
    cafe = auto()
    coffee_shop = auto()
    bar = auto()
    bakery = auto()
    fast_food = auto()


class VenueModel(SoftDeleteMixin, IdentityAuditBase):
    __tablename__ = "venue"

    yelp_id: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(255))
    image_url: Mapped[str | None] = mapped_column(String(2048), default=None)
    yelp_url: Mapped[str | None] = mapped_column(String(2048), default=None)
    menu_url: Mapped[str | None] = mapped_column(String(2048), default=None)
    category: Mapped[VenueCategory] = mapped_column(
        SAEnum(VenueCategory, name="venue_category")
    )
    review_count: Mapped[int | None] = mapped_column(Integer, default=None)
    rating: Mapped[float | None] = mapped_column(Float, default=None)
    price: Mapped[str | None] = mapped_column(String(16), default=None)
    phone: Mapped[str | None] = mapped_column(String(32), default=None)

    latitude: Mapped[float | None] = mapped_column(Float, default=None)
    longitude: Mapped[float | None] = mapped_column(Float, default=None)

    address1: Mapped[str | None] = mapped_column(String(255), default=None)
    address2: Mapped[str | None] = mapped_column(String(255), default=None)
    address3: Mapped[str | None] = mapped_column(String(255), default=None)
    city: Mapped[str | None] = mapped_column(String(255), default=None)
    zip_code: Mapped[str | None] = mapped_column(String(32), default=None)
    state: Mapped[str | None] = mapped_column(String(32), default=None)
    country: Mapped[str | None] = mapped_column(String(2), default=None)

    business_hours: Mapped[list[dict[str, object]] | None] = mapped_column(
        JSON, default=None
    )

    raw_yelp: Mapped[dict[str, object] | None] = mapped_column(JSON, default=None)

    @property
    def full_address(self) -> str | None:
        address_line = (
            ", ".join(part for part in (self.address1, self.address2) if part) or None
        )
        region = " ".join(part for part in (self.state, self.zip_code) if part) or None
        full_address = ", ".join(
            part for part in (address_line, self.city, region, self.country) if part
        )
        return full_address or None
