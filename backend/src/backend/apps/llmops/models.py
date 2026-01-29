from enum import StrEnum, auto

from advanced_alchemy.base import IdentityAuditBase
from sqlalchemy import (
    JSON,
    BigInteger,
    CheckConstraint,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    desc,
)
from sqlalchemy import Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy_utils import generic_relationship


class RunStatus(StrEnum):
    PENDING = auto()
    SUCCESS = auto()
    ERROR = auto()


class PromptModel(IdentityAuditBase):
    __tablename__ = "prompt"
    __table_args__ = (
        UniqueConstraint("agent_name", "version", name="uq_prompt_agent_version"),
        Index(
            "ix_prompt_agent_name_version_desc",
            "agent_name",
            desc("version"),
        ),
        CheckConstraint("version > 0", name="ck_prompt_version_positive"),
    )

    agent_name: Mapped[str] = mapped_column(String(128), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)

    runs: Mapped[list[RunModel]] = relationship(
        back_populates="prompt",
        cascade="all, delete-orphan",
        lazy="raise",
    )


class RunModel(IdentityAuditBase):
    __tablename__ = "run"
    __table_args__ = (
        Index("ix_run_job_lookup", "job_type", "job_id"),
        UniqueConstraint(
            "job_type",
            "job_id",
            "stage",
            "attempt",
            name="uq_run_job_stage_attempt",
        ),
        CheckConstraint("attempt >= 1", name="ck_run_attempt_positive"),
        CheckConstraint("latency_ms >= 0", name="ck_run_latency_non_negative"),
        CheckConstraint(
            "(confidence IS NULL) OR (confidence >= 0 AND confidence <= 1)",
            name="ck_run_confidence_range",
        ),
    )

    job_type: Mapped[str] = mapped_column(String(64), nullable=False)
    job_id: Mapped[int] = mapped_column(BigInteger, nullable=False)

    prompt_id: Mapped[int] = mapped_column(
        ForeignKey("prompt.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    stage: Mapped[str] = mapped_column(String(64), nullable=False)
    attempt: Mapped[int] = mapped_column(Integer, nullable=False)
    model: Mapped[str] = mapped_column(String(128), nullable=False)

    input_json: Mapped[dict[str, object] | None] = mapped_column(JSON, default=None)
    output_json: Mapped[dict[str, object] | None] = mapped_column(JSON, default=None)

    status: Mapped[RunStatus] = mapped_column(
        SAEnum(
            RunStatus,
            name="run_status",
            values_callable=lambda enum_cls: [member.value for member in enum_cls],
        ),
        nullable=False,
        default=RunStatus.PENDING,
    )
    latency_ms: Mapped[int | None] = mapped_column(Integer, default=None)

    error_message: Mapped[str | None] = mapped_column(Text, default=None)
    confidence: Mapped[float | None] = mapped_column(Float, default=None)

    prompt: Mapped[PromptModel] = relationship(
        back_populates="runs",
        lazy="raise",
    )
    job: Mapped[object] = generic_relationship("job_type", "job_id")
