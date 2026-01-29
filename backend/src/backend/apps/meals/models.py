import datetime
from enum import StrEnum, auto

from advanced_alchemy.base import IdentityAuditBase
from advanced_alchemy.types import BigIntIdentity, DateTimeUTC
from sqlalchemy import JSON, Float, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy_utils import generic_relationship

from backend.db.helpers import sa_enum_from_values


class MacroEnrichmentJobStatus(StrEnum):
    RESOLVING = auto()
    RESOLVED = auto()
    APPLYING = auto()
    APPLIED = auto()
    SKIPPED_LOW_CONFIDENCE = auto()
    FAILED_RESOLVE = auto()
    FAILED_APPLY = auto()


class MacroEnrichmentJobModel(IdentityAuditBase):
    __tablename__ = "macro_enrichment_job"
    __table_args__ = (
        Index("ix_macro_enrichment_job_target_type", "target_type"),
        Index(
            "ix_macro_enrichment_job_target_lookup",
            "target_type",
            "target_id",
        ),
    )

    target_type: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )
    target_id: Mapped[int] = mapped_column(
        BigIntIdentity,
        nullable=False,
    )
    status: Mapped[MacroEnrichmentJobStatus] = mapped_column(
        sa_enum_from_values(MacroEnrichmentJobStatus, "macro_enrichment_job_status"),
        default=MacroEnrichmentJobStatus.RESOLVING,
        nullable=False,
        index=True,
    )
    resolve_attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    apply_attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    resolve_model: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    apply_threshold: Mapped[float] = mapped_column(Float, nullable=False)

    resolved_payload: Mapped[dict[str, object]] = mapped_column(
        JSON,
        default=dict,
        nullable=False,
    )
    resolved_at: Mapped[datetime.datetime | None] = mapped_column(
        DateTimeUTC(timezone=True),
        default=None,
    )
    applied_at: Mapped[datetime.datetime | None] = mapped_column(
        DateTimeUTC(timezone=True),
        default=None,
    )
    last_error: Mapped[str | None] = mapped_column(String(512), default=None)

    target: Mapped[object] = generic_relationship("target_type", "target_id")
