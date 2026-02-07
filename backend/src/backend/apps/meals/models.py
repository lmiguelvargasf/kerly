import datetime
from enum import StrEnum, auto

from advanced_alchemy.base import IdentityAuditBase
from advanced_alchemy.types import DateTimeUTC
from sqlalchemy import (
    CheckConstraint,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    and_,
    case,
    cast,
    func,
    or_,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, column_property, foreign, mapped_column, relationship

from backend.apps.llmops.models import RunModel
from backend.apps.venues.models import MenuItemModel
from backend.db.helpers import sa_enum_from_values


class MacroSyncJobStatus(StrEnum):
    PENDING = auto()
    RESOLVED = auto()
    SYNCED = auto()
    FAILED = auto()


class MacroSyncFailedStage(StrEnum):
    RESOLVE = auto()
    SYNC = auto()


class MacroSyncJobModel(IdentityAuditBase):
    __tablename__ = "macro_sync_job"
    __table_args__ = (
        Index("ix_macro_sync_job_menu_item_id", "menu_item_id"),
        Index("ix_macro_sync_job_status", "status"),
        CheckConstraint(
            "(status = 'failed' AND failed_stage IS NOT NULL) OR "
            "(status <> 'failed' AND failed_stage IS NULL)",
            name="ck_macro_sync_failed_stage_consistent",
        ),
    )

    menu_item_id: Mapped[int] = mapped_column(
        ForeignKey("menu_item.id", ondelete="CASCADE"),
        nullable=False,
    )
    status: Mapped[MacroSyncJobStatus] = mapped_column(
        sa_enum_from_values(MacroSyncJobStatus, "macro_sync_job_status"),
        default=MacroSyncJobStatus.PENDING,
        server_default=text("'pending'"),
        nullable=False,
    )
    synced_attempts: Mapped[int] = mapped_column(
        Integer,
        default=0,
        server_default=text("0"),
        nullable=False,
    )
    payload: Mapped[dict[str, object] | None] = mapped_column(
        JSONB(none_as_null=True),
        default=None,
    )
    confidence: Mapped[float | None] = column_property(
        case(
            (
                func.jsonb_typeof(payload["confidence"]) == "number",
                cast(payload["confidence"].astext, Float),
            ),
            else_=None,
        )
    )
    error_message: Mapped[str | None] = mapped_column(Text, default=None)
    failed_stage: Mapped[MacroSyncFailedStage | None] = mapped_column(
        sa_enum_from_values(MacroSyncFailedStage, "macro_sync_failed_stage"),
        default=None,
    )
    synced_at: Mapped[datetime.datetime | None] = mapped_column(
        DateTimeUTC(timezone=True),
        default=None,
    )
    last_error: Mapped[str | None] = mapped_column(String(512), default=None)

    menu_item: Mapped[MenuItemModel] = relationship("MenuItemModel", lazy="raise")

    runs: Mapped[list[RunModel]] = relationship(
        RunModel,
        primaryjoin=lambda: and_(
            foreign(RunModel.job_id) == MacroSyncJobModel.id,
            or_(
                RunModel.job_type == "MacroSyncJobModel",
                RunModel.job_type == "macro_sync_job",
            ),
        ),
        viewonly=True,
        order_by="RunModel.created_at.desc()",
        lazy="raise",
    )

    @property
    def is_resolved_or_synced(self) -> bool:
        return self.status in {MacroSyncJobStatus.RESOLVED, MacroSyncJobStatus.SYNCED}

    @property
    def is_failed_for_resolve_stage(self) -> bool:
        return (
            self.status == MacroSyncJobStatus.FAILED
            and self.failed_stage == MacroSyncFailedStage.RESOLVE
        )

    @property
    def is_failed_for_sync_stage(self) -> bool:
        return (
            self.status == MacroSyncJobStatus.FAILED
            and self.failed_stage == MacroSyncFailedStage.SYNC
        )

    @property
    def is_failed_for_non_resolve_stage(self) -> bool:
        return self.status == MacroSyncJobStatus.FAILED and self.failed_stage not in {
            None,
            MacroSyncFailedStage.RESOLVE,
        }

    @property
    def is_failed_for_non_sync_stage(self) -> bool:
        return self.status == MacroSyncJobStatus.FAILED and self.failed_stage not in {
            None,
            MacroSyncFailedStage.SYNC,
        }

    @property
    def is_ready_for_resolve(self) -> bool:
        return (
            self.status == MacroSyncJobStatus.PENDING
            or self.is_failed_for_resolve_stage
        )

    @property
    def is_ready_for_sync(self) -> bool:
        return self.status == MacroSyncJobStatus.RESOLVED or (
            self.is_failed_for_sync_stage
        )

    def start_sync_attempt(self) -> int:
        if self.is_failed_for_resolve_stage:
            self.status = MacroSyncJobStatus.PENDING
        elif self.is_failed_for_sync_stage:
            self.status = MacroSyncJobStatus.RESOLVED

        self.synced_attempts = (self.synced_attempts or 0) + 1
        self.error_message = None
        self.last_error = None
        self.failed_stage = None
        return self.synced_attempts

    def mark_failed(
        self,
        stage: MacroSyncFailedStage,
        message: str,
        *,
        last_error: str | None = None,
    ) -> None:
        self.status = MacroSyncJobStatus.FAILED
        self.failed_stage = stage
        self.error_message = message
        self.last_error = last_error or message

    def mark_resolved(
        self,
        payload: dict[str, object],
    ) -> None:
        self.status = MacroSyncJobStatus.RESOLVED
        self.payload = payload
        self.failed_stage = None
        self.error_message = None
        self.last_error = None

    def mark_synced(
        self,
        *,
        synced_at: datetime.datetime | None = None,
    ) -> None:
        self.status = MacroSyncJobStatus.SYNCED
        self.failed_stage = None
        self.error_message = None
        self.last_error = None
        self.synced_at = synced_at or datetime.datetime.now(datetime.UTC)
