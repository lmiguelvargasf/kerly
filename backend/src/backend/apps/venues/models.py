import datetime
from decimal import Decimal
from enum import StrEnum, auto
from typing import TypedDict

import httpx
from advanced_alchemy.base import IdentityAuditBase
from advanced_alchemy.types import DateTimeUTC
from sqlalchemy import (
    JSON,
    CheckConstraint,
    Float,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.apps.mixins import SoftDeleteMixin
from backend.db.helpers import sa_enum_from_values


class VenueCategory(StrEnum):
    RESTAURANT = auto()
    CAFE = auto()
    COFFEE_SHOP = auto()
    BAR = auto()
    BAKERY = auto()
    FAST_FOOD = auto()


class VenueModel(SoftDeleteMixin, IdentityAuditBase):
    __tablename__ = "venue"

    yelp_id: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(255))
    category: Mapped[VenueCategory] = mapped_column(
        sa_enum_from_values(VenueCategory, "venue_category")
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

    def is_menu_url_valid(
        self,
        client: httpx.Client,
        *,
        timeout: httpx.Timeout | None = None,
    ) -> bool:
        if not self.menu_url:
            return False

        try:
            response = client.head(
                self.menu_url,
                follow_redirects=True,
                timeout=timeout or httpx.Timeout(5.0),
            )
        except httpx.HTTPError:
            return False

        return response.is_success

    async def is_menu_url_valid_async(
        self,
        client: httpx.AsyncClient,
        *,
        request_timeout: httpx.Timeout | None = None,
    ) -> bool:
        if not self.menu_url:
            return False

        try:
            response = await client.head(
                self.menu_url,
                follow_redirects=True,
                timeout=request_timeout or httpx.Timeout(5.0),
            )
        except httpx.HTTPError:
            return False

        return response.is_success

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
    menu_sync_jobs: Mapped[list[MenuSyncJobModel]] = relationship(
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


class MenuItemModel(IdentityAuditBase):
    __tablename__ = "menu_item"
    __table_args__ = (
        Index("ix_menu_item_venue_name", "venue_id", "name"),
        UniqueConstraint("venue_id", "position", name="uq_menu_item_venue_position"),
    )

    venue_id: Mapped[int] = mapped_column(
        ForeignKey("venue.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )

    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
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
    PENDING = auto()
    FETCHING = auto()
    FETCHED = auto()
    EXTRACTING = auto()
    EXTRACTED = auto()
    VALIDATED = auto()
    DONE = auto()
    FAILED_EXTRACT = auto()
    FAILED = auto()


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
        sa_enum_from_values(MenuIngestionJobStatus, "menu_ingestion_job_status"),
        default=MenuIngestionJobStatus.PENDING,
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


class MenuSyncStatus(StrEnum):
    PENDING = auto()
    URL_VALIDATED = auto()
    NO_MENU_URL = auto()
    EXTRACTED = auto()
    SYNCED = auto()
    FAILED = auto()


class URLResolutionMethod(StrEnum):
    YELP = auto()
    SEARCH = auto()
    MANUAL = auto()


class MenuSyncFailedStage(StrEnum):
    URL = auto()
    EXTRACT = auto()
    SYNC = auto()


class MenuSyncSummary(TypedDict):
    total_items: int
    created: int
    updated: int
    skipped: int


class MenuSyncJobModel(IdentityAuditBase):
    __tablename__ = "menu_sync_job"
    __table_args__ = (
        # Attemps must be non-negative
        CheckConstraint(
            "url_validation_attempts >= 0", name="ck_menu_sync_url_attempts_ge_0"
        ),
        CheckConstraint(
            "extraction_attempts >= 0", name="ck_menu_sync_extraction_attempts_ge_0"
        ),
        # failed_stage is set IFF status == 'failed'
        CheckConstraint(
            "(status = 'failed' AND failed_stage IS NOT NULL) OR "
            "(status <> 'failed' AND failed_stage IS NULL)",
            name="ck_menu_sync_failed_stage_consistent",
        ),
        # If status says we have a usable URL, final_url must exist
        CheckConstraint(
            "(status NOT IN ('url_validated','extracted','synced')) OR "
            "(final_url IS NOT NULL)",
            name="ck_menu_sync_final_url_when_validated_or_later",
        ),
        # If no_menu_url, final_url must be NULL
        CheckConstraint(
            "(status <> 'no_menu_url') OR (final_url IS NULL)",
            name="ck_menu_sync_no_menu_url_has_no_final_url",
        ),
        # If extracted/synced, payload must exist
        CheckConstraint(
            "(status NOT IN ('extracted','synced')) OR (extracted_payload IS NOT NULL)",
            name="ck_menu_sync_payload_when_extracted_or_synced",
        ),
        # If final_url is set, resolution method must be set
        CheckConstraint(
            "(final_url IS NULL) OR (url_resolution_method IS NOT NULL)",
            name="ck_menu_sync_resolution_method_when_final_url",
        ),
    )

    venue_id: Mapped[int] = mapped_column(
        ForeignKey("venue.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    status: Mapped[MenuSyncStatus] = mapped_column(
        sa_enum_from_values(MenuSyncStatus, "menu_sync_status"),
        default=MenuSyncStatus.PENDING,
        server_default=text("'pending'"),
        nullable=False,
        index=True,
    )

    original_url: Mapped[str | None] = mapped_column(String(2048), default=None)
    final_url: Mapped[str | None] = mapped_column(String(2048), default=None)
    url_resolution_method: Mapped[URLResolutionMethod | None] = mapped_column(
        sa_enum_from_values(URLResolutionMethod, "menu_sync_url_resolution_method"),
        nullable=True,
        default=None,
    )

    url_validation_attempts: Mapped[int] = mapped_column(
        Integer,
        default=0,
        server_default=text("0"),
        nullable=False,
    )
    extraction_attempts: Mapped[int] = mapped_column(
        Integer,
        default=0,
        server_default=text("0"),
        nullable=False,
    )

    extracted_payload: Mapped[dict[str, object] | None] = mapped_column(
        JSONB(none_as_null=True), default=None
    )
    url_validated_at: Mapped[datetime.datetime | None] = mapped_column(
        DateTimeUTC(timezone=True),
        default=None,
    )
    extracted_at: Mapped[datetime.datetime | None] = mapped_column(
        DateTimeUTC(timezone=True),
        default=None,
    )
    synced_at: Mapped[datetime.datetime | None] = mapped_column(
        DateTimeUTC(timezone=True),
        default=None,
    )

    summary: Mapped[MenuSyncSummary | None] = mapped_column(
        JSONB(none_as_null=True), default=None
    )
    failed_stage: Mapped[MenuSyncFailedStage | None] = mapped_column(
        sa_enum_from_values(MenuSyncFailedStage, "menu_sync_failed_stage"),
        default=None,
    )
    error_message: Mapped[str | None] = mapped_column(Text, default=None)

    venue: Mapped[VenueModel] = relationship(
        back_populates="menu_sync_jobs",
        lazy="raise",
    )
