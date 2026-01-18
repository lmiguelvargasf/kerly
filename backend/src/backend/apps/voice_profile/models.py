from advanced_alchemy.base import IdentityAuditBase
from sqlalchemy import ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column


class VoiceProfileModel(IdentityAuditBase):
    __tablename__ = "voice_profile"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("user.id", ondelete="CASCADE"),
        unique=True,
        index=True,
    )
    weight: Mapped[str] = mapped_column(String(64))
    height: Mapped[str] = mapped_column(String(64))
    activity_level: Mapped[str] = mapped_column(String(255))
    goal: Mapped[str] = mapped_column(String(255))
