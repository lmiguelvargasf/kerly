from advanced_alchemy.base import IdentityAuditBase
from sqlalchemy import JSON, Boolean, Float, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from backend.apps.mixins import SoftDeleteMixin


class VenueModel(SoftDeleteMixin, IdentityAuditBase):
    __tablename__ = "venue"

    yelp_id: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    alias: Mapped[str | None] = mapped_column(String(255), default=None)
    name: Mapped[str] = mapped_column(String(255))
    image_url: Mapped[str | None] = mapped_column(String(2048), default=None)
    is_closed: Mapped[bool] = mapped_column(Boolean, default=False)
    yelp_url: Mapped[str | None] = mapped_column(String(2048), default=None)
    review_count: Mapped[int | None] = mapped_column(Integer, default=None)
    rating: Mapped[float | None] = mapped_column(Float, default=None)
    price: Mapped[str | None] = mapped_column(String(16), default=None)
    phone: Mapped[str | None] = mapped_column(String(32), default=None)
    display_phone: Mapped[str | None] = mapped_column(String(64), default=None)
    distance_meters: Mapped[float | None] = mapped_column(Float, default=None)

    latitude: Mapped[float | None] = mapped_column(Float, default=None)
    longitude: Mapped[float | None] = mapped_column(Float, default=None)

    address1: Mapped[str | None] = mapped_column(String(255), default=None)
    address2: Mapped[str | None] = mapped_column(String(255), default=None)
    address3: Mapped[str | None] = mapped_column(String(255), default=None)
    city: Mapped[str | None] = mapped_column(String(255), default=None)
    zip_code: Mapped[str | None] = mapped_column(String(32), default=None)
    state: Mapped[str | None] = mapped_column(String(32), default=None)
    country: Mapped[str | None] = mapped_column(String(2), default=None)
    display_address: Mapped[list[str] | None] = mapped_column(JSON, default=None)

    categories: Mapped[list[dict[str, str]] | None] = mapped_column(JSON, default=None)
    transactions: Mapped[list[str] | None] = mapped_column(JSON, default=None)
    business_hours: Mapped[list[dict[str, object]] | None] = mapped_column(
        JSON, default=None
    )
    attributes: Mapped[dict[str, object] | None] = mapped_column(JSON, default=None)
