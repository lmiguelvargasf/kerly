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
    and_,
    or_,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, foreign, mapped_column, relationship

from backend.apps.llmops.models import RunModel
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

    async def is_menu_url_valid(
        self,
        client: httpx.AsyncClient,
    ) -> bool:
        if not self.menu_url:
            return False

        try:
            response = await client.head(
                self.menu_url,
                follow_redirects=True,
            )
        except httpx.HTTPError:
            return False

        return response.is_success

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


class MenuItemMacroStatus(StrEnum):
    PENDING = auto()
    COMPUTED = auto()
    FAILED = auto()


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
    macro_status: Mapped[MenuItemMacroStatus] = mapped_column(
        sa_enum_from_values(MenuItemMacroStatus, "menu_item_macro_status"),
        default=MenuItemMacroStatus.PENDING,
        server_default=text("'pending'"),
        nullable=False,
    )

    categories: Mapped[list[str] | None] = mapped_column(JSON, default=None)

    venue: Mapped[VenueModel] = relationship(
        back_populates="menu_items",
        lazy="raise",
    )

    @property
    def has_complete_macros(self) -> bool:
        return (
            self.calories is not None
            and self.protein_g is not None
            and self.carbs_g is not None
            and self.fat_g is not None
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
    URL_RESOLVED = auto()
    NO_URL_FOUND = auto()
    EXTRACTED = auto()
    SYNCED = auto()
    FAILED = auto()


class URLResolutionMethod(StrEnum):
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
            "(status NOT IN ('url_resolved','extracted','synced')) OR "
            "(final_url IS NOT NULL)",
            name="ck_menu_sync_final_url_when_validated_or_later",
        ),
        # If no_url_found, final_url must be NULL
        CheckConstraint(
            "(status <> 'no_url_found') OR (final_url IS NULL)",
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

    extracted_payload: Mapped[dict[str, object] | None] = mapped_column(
        JSONB(none_as_null=True), default=None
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

    runs: Mapped[list[RunModel]] = relationship(
        RunModel,
        primaryjoin=lambda: and_(
            foreign(RunModel.job_id) == MenuSyncJobModel.id,
            or_(
                RunModel.job_type == "MenuSyncJobModel",
                RunModel.job_type == "menu_sync_job",
            ),
        ),
        viewonly=True,
        order_by="RunModel.created_at.desc()",
        lazy="raise",
    )

    @property
    def is_url_resolved_or_later(self) -> bool:
        return self.status in {
            MenuSyncStatus.URL_RESOLVED,
            MenuSyncStatus.EXTRACTED,
            MenuSyncStatus.SYNCED,
        }

    @property
    def is_failed_for_non_url_stage(self) -> bool:
        return self.status == MenuSyncStatus.FAILED and self.failed_stage not in {
            None,
            MenuSyncFailedStage.URL,
        }

    @property
    def can_mark_no_url_found(self) -> bool:
        return self.status not in {
            MenuSyncStatus.NO_URL_FOUND,
            MenuSyncStatus.FAILED,
        }

    @property
    def is_failed_for_url_stage(self) -> bool:
        return (
            self.status == MenuSyncStatus.FAILED
            and self.failed_stage == MenuSyncFailedStage.URL
        )

    @property
    def is_url_resolution_terminal(self) -> bool:
        return (
            self.status == MenuSyncStatus.NO_URL_FOUND or self.is_failed_for_url_stage
        )

    @property
    def is_failed_for_extract_stage(self) -> bool:
        return (
            self.status == MenuSyncStatus.FAILED
            and self.failed_stage == MenuSyncFailedStage.EXTRACT
        )

    @property
    def is_ready_for_extraction(self) -> bool:
        return self.status == MenuSyncStatus.URL_RESOLVED or (
            self.status == MenuSyncStatus.FAILED
            and self.failed_stage == MenuSyncFailedStage.EXTRACT
        )

    @property
    def is_extracted_or_synced(self) -> bool:
        return self.status in {MenuSyncStatus.EXTRACTED, MenuSyncStatus.SYNCED}

    @property
    def is_failed_for_non_extract_stage(self) -> bool:
        return self.status == MenuSyncStatus.FAILED and self.failed_stage not in {
            None,
            MenuSyncFailedStage.EXTRACT,
        }

    @property
    def is_failed_for_non_sync_stage(self) -> bool:
        return self.status == MenuSyncStatus.FAILED and self.failed_stage not in {
            None,
            MenuSyncFailedStage.SYNC,
        }

    @property
    def is_ready_for_sync(self) -> bool:
        return self.status == MenuSyncStatus.EXTRACTED or (
            self.status == MenuSyncStatus.FAILED
            and self.failed_stage == MenuSyncFailedStage.SYNC
        )

    def mark_failed(
        self,
        stage: MenuSyncFailedStage,
        message: str,
    ) -> None:
        self.status = MenuSyncStatus.FAILED
        self.failed_stage = stage
        self.error_message = message

    def mark_url_resolved(
        self,
        url: str,
        method: URLResolutionMethod,
        *,
        resolved_at: datetime.datetime | None = None,
    ) -> None:
        self.final_url = url
        self.url_resolution_method = method
        self.status = MenuSyncStatus.URL_RESOLVED
        self.url_validated_at = resolved_at or datetime.datetime.now(datetime.UTC)
        self.failed_stage = None
        self.error_message = None

    def mark_no_url_found(self) -> None:
        self.status = MenuSyncStatus.NO_URL_FOUND
        self.final_url = None
        self.url_resolution_method = None
        self.url_validated_at = None
        self.failed_stage = None
        self.error_message = None

    def start_url_validation_attempt(self) -> int:
        self.url_validation_attempts = (self.url_validation_attempts or 0) + 1
        self.failed_stage = None
        self.error_message = None
        return self.url_validation_attempts

    def start_extraction_attempt(self) -> int:
        self.extraction_attempts = (self.extraction_attempts or 0) + 1
        self.failed_stage = None
        self.error_message = None
        return self.extraction_attempts

    def mark_extracted(
        self,
        payload: dict[str, object],
        *,
        extracted_at: datetime.datetime | None = None,
    ) -> None:
        self.status = MenuSyncStatus.EXTRACTED
        self.extracted_payload = payload
        self.extracted_at = extracted_at or datetime.datetime.now(datetime.UTC)
        self.failed_stage = None
        self.error_message = None

    def mark_synced(
        self,
        summary: MenuSyncSummary,
        *,
        synced_at: datetime.datetime | None = None,
    ) -> None:
        self.status = MenuSyncStatus.SYNCED
        self.summary = summary
        self.synced_at = synced_at or datetime.datetime.now(datetime.UTC)
        self.failed_stage = None
        self.error_message = None
