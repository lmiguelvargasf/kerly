import datetime
from decimal import Decimal
from enum import StrEnum, auto
from typing import TypedDict

from advanced_alchemy.base import IdentityAuditBase
from advanced_alchemy.types import DateTimeUTC
from sqlalchemy import (
    JSON,
    Float,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    event,
)
from sqlalchemy import Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.apps.mixins import SoftDeleteMixin
from backend.apps.venues.menu_ingestion.normalize import (
    make_dedupe_key,
    normalize_name,
)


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
    category: Mapped[VenueCategory] = mapped_column(
        SAEnum(VenueCategory, name="venue_category")
    )
    image_url: Mapped[str | None] = mapped_column(String(2048), default=None)
    yelp_url: Mapped[str | None] = mapped_column(String(2048), default=None)
    menu_url: Mapped[str | None] = mapped_column(String(2048), default=None)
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
    state: Mapped[str | None] = mapped_column(String(32), default=None)
    zip_code: Mapped[str | None] = mapped_column(String(32), default=None)
    country: Mapped[str | None] = mapped_column(String(2), default=None)

    business_hours: Mapped[list[dict[str, object]] | None] = mapped_column(
        JSON, default=None
    )
    raw_yelp: Mapped[dict[str, object] | None] = mapped_column(JSON, default=None)

    menu_items: Mapped[list[MenuItemModel]] = relationship(
        back_populates="venue",
        cascade="all, delete-orphan",
        lazy="raise",
        order_by="MenuItemModel.position",
    )

    menu_ingestion_jobs: Mapped[list[MenuIngestionJobModel]] = relationship(
        back_populates="venue",
        cascade="all, delete-orphan",
        lazy="raise",
    )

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


class MenuItemModel(SoftDeleteMixin, IdentityAuditBase):
    __tablename__ = "menu_item"
    __table_args__ = (
        Index("ix_menu_item_venue_position", "venue_id", "position"),
        UniqueConstraint("venue_id", "dedupe_key", name="uq_menu_item_venue_dedupe"),
    )

    venue_id: Mapped[int] = mapped_column(
        ForeignKey("venue.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    normalized_name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        default="",
        index=True,
    )
    dedupe_key: Mapped[str] = mapped_column(
        String(512),
        nullable=False,
        index=True,
    )
    description: Mapped[str | None] = mapped_column(Text, default=None)
    image_url: Mapped[str | None] = mapped_column(String(2048), default=None)

    price: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), default=None)

    calories: Mapped[int | None] = mapped_column(Integer, default=None)
    protein_g: Mapped[Decimal | None] = mapped_column(Numeric(6, 2), default=None)
    carbs_g: Mapped[Decimal | None] = mapped_column(Numeric(6, 2), default=None)
    fat_g: Mapped[Decimal | None] = mapped_column(Numeric(6, 2), default=None)

    categories: Mapped[list[str] | None] = mapped_column(JSON, default=None)

    venue: Mapped[VenueModel] = relationship(
        back_populates="menu_items",
        lazy="raise",
    )


class MenuIngestionJobStatus(StrEnum):
    pending = auto()
    fetching = auto()
    fetched = auto()
    extracting = auto()
    extracted = auto()
    validated = auto()
    done = auto()
    failed_extract = auto()
    failed = auto()


class MenuIngestionPersistSummary(TypedDict):
    items_total: int
    items_created: int
    items_updated: int
    items_skipped: int
    deduped_within_payload: int
    warnings: list[str]
    confidence: float | None
    errors: list[str]


class MenuIngestionJobModel(IdentityAuditBase):
    __tablename__ = "menu_ingestion_job"

    venue_id: Mapped[int] = mapped_column(
        ForeignKey("venue.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    menu_url: Mapped[str] = mapped_column(String(2048))
    status: Mapped[MenuIngestionJobStatus] = mapped_column(
        SAEnum(MenuIngestionJobStatus, name="menu_ingestion_job_status"),
        default=MenuIngestionJobStatus.pending,
        nullable=False,
        index=True,
    )
    fetch_attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    extract_attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    final_url: Mapped[str | None] = mapped_column(String(2048), default=None)
    http_status: Mapped[int | None] = mapped_column(Integer, default=None)
    content_type_detected: Mapped[str | None] = mapped_column(
        String(64),
        default=None,
    )
    content_bytes: Mapped[int | None] = mapped_column(Integer, default=None)
    content_blob: Mapped[bytes | None] = mapped_column(
        LargeBinary,
        default=None,
    )
    content_sha256: Mapped[str | None] = mapped_column(String(64), default=None)
    fetched_at: Mapped[datetime.datetime | None] = mapped_column(
        DateTimeUTC(timezone=True),
        default=None,
    )
    extracted_payload: Mapped[dict[str, object] | None] = mapped_column(
        JSON,
        default=None,
    )
    persist_summary: Mapped[MenuIngestionPersistSummary | None] = mapped_column(
        JSON,
        default=None,
    )
    extracted_at: Mapped[datetime.datetime | None] = mapped_column(
        DateTimeUTC(timezone=True),
        default=None,
    )
    extract_model: Mapped[str] = mapped_column(
        String(128),
        default="",
        nullable=False,
    )
    last_error: Mapped[str | None] = mapped_column(String(512), default=None)

    venue: Mapped[VenueModel] = relationship(
        back_populates="menu_ingestion_jobs",
        lazy="raise",
    )


def _apply_menu_item_dedupe_fields(target: MenuItemModel) -> None:
    if not target.name:
        return
    normalized = normalize_name(target.name)
    if not target.normalized_name or target.normalized_name != normalized:
        target.normalized_name = normalized
    if not target.dedupe_key:
        target.dedupe_key = make_dedupe_key(normalized, target.price)


@event.listens_for(MenuItemModel, "before_insert")
def _menu_item_before_insert(
    _: object,
    __: object,
    target: MenuItemModel,
) -> None:
    _apply_menu_item_dedupe_fields(target)


@event.listens_for(MenuItemModel, "before_update")
def _menu_item_before_update(
    _: object,
    __: object,
    target: MenuItemModel,
) -> None:
    _apply_menu_item_dedupe_fields(target)
