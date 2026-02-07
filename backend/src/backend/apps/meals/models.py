import datetime
from enum import StrEnum, auto
from typing import TYPE_CHECKING

from advanced_alchemy.base import IdentityAuditBase
from advanced_alchemy.types import DateTimeUTC
from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    and_,
    or_,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, foreign, mapped_column, relationship

from backend.apps.llmops.models import RunModel
from backend.db.helpers import sa_enum_from_values

if TYPE_CHECKING:
    from backend.apps.venues.models import MenuItemModel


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

    menu_item: Mapped[MenuItemModel] = relationship(lazy="raise")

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
