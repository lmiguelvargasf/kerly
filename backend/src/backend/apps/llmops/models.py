import re
from enum import StrEnum, auto

from advanced_alchemy.base import IdentityAuditBase
from sqlalchemy import (
    JSON,
    BigInteger,
    CheckConstraint,
    Float,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy_utils import generic_relationship

from backend.db.helpers import sa_enum_from_values


class RunStatus(StrEnum):
    PENDING = auto()
    SUCCESS = auto()
    ERROR = auto()


class RunModel(IdentityAuditBase):
    __tablename__ = "run"
    __table_args__ = (
        Index("ix_run_job_lookup", "job_type", "job_id"),
        Index("ix_run_feature", "feature"),
        UniqueConstraint(
            "job_type",
            "job_id",
            "stage",
            "attempt",
            name="uq_run_job_stage_attempt",
        ),
        CheckConstraint(
            "(job_type IS NULL) = (job_id IS NULL)",
            name="ck_run_job_pair_nullity",
        ),
        CheckConstraint("attempt >= 1", name="ck_run_attempt_positive"),
        CheckConstraint("latency_ms >= 0", name="ck_run_latency_non_negative"),
        CheckConstraint(
            "(confidence IS NULL) OR (confidence >= 0 AND confidence <= 1)",
            name="ck_run_confidence_range",
        ),
    )

    job_type: Mapped[str | None] = mapped_column(
        String(64), nullable=True, default=None
    )
    job_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True, default=None)

    stage: Mapped[str] = mapped_column(String(64), nullable=False)
    attempt: Mapped[int] = mapped_column(Integer, nullable=False)
    model: Mapped[str] = mapped_column(String(128), nullable=False)
    prompt: Mapped[str | None] = mapped_column(Text, default=None)
    feature: Mapped[str | None] = mapped_column(String(64), default=None)

    input_json: Mapped[dict[str, object] | None] = mapped_column(JSON, default=None)
    output_json: Mapped[dict[str, object] | None] = mapped_column(JSON, default=None)

    status: Mapped[RunStatus] = mapped_column(
        sa_enum_from_values(RunStatus, "run_status"),
        nullable=False,
        default=RunStatus.PENDING,
    )
    latency_ms: Mapped[int | None] = mapped_column(Integer, default=None)

    error_message: Mapped[str | None] = mapped_column(Text, default=None)
    confidence: Mapped[float | None] = mapped_column(Float, default=None)

    job: Mapped[object | None] = generic_relationship("job_type", "job_id")

    @staticmethod
    def _normalize_job_identity(job_type: str) -> str:
        raw = job_type.split(".")[-1]
        raw = raw.removesuffix("Model")
        if "_" in raw:
            return raw.lower().replace("_", "-")
        snake = re.sub(r"(?<!^)(?=[A-Z])", "_", raw).lower()
        return snake.replace("_", "-")

    @staticmethod
    def _normalize_job_label(job_type: str) -> str:
        raw = job_type.split(".")[-1]
        raw = raw.removesuffix("Model")
        if "_" in raw:
            return raw.replace("_", " ")
        return re.sub(r"(?<!^)(?=[A-Z])", " ", raw)

    @property
    def job_admin_url(self) -> str | None:
        if not self.job_type or not self.job_id:
            return None
        identity = self._normalize_job_identity(self.job_type)
        return f"/admin/{identity}/detail/{self.job_id}"

    @property
    def job_admin_link(self) -> dict[str, str] | None:
        if not self.job_type or not self.job_id:
            return None
        label = self._normalize_job_label(self.job_type)
        identity = self._normalize_job_identity(self.job_type)
        job_admin_url = f"/admin/{identity}/detail/{self.job_id}"
        return {
            "model": label,
            "identifier": str(self.job_id),
            "label": f"{label} - {self.job_id}",
            "url": job_admin_url,
        }

    def merge_io(
        self,
        *,
        input_updates: dict[str, object] | None = None,
        output_updates: dict[str, object] | None = None,
    ) -> None:
        if input_updates:
            self.input_json = {**(self.input_json or {}), **input_updates}
        if output_updates:
            self.output_json = {**(self.output_json or {}), **output_updates}
