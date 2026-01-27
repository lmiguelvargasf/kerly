from decimal import Decimal

from advanced_alchemy.base import IdentityAuditBase
from sqlalchemy import Numeric, String
from sqlalchemy.orm import Mapped, mapped_column


class SearchRegionModel(IdentityAuditBase):
    """All distance measurements are stored in meters."""

    __tablename__ = "search_region"

    name: Mapped[str] = mapped_column(String(255), index=True)
    center_latitude: Mapped[Decimal] = mapped_column(Numeric(10, 7))
    center_longitude: Mapped[Decimal] = mapped_column(Numeric(10, 7))
    box_half_width: Mapped[Decimal] = mapped_column(Numeric(10, 3))
    box_half_height: Mapped[Decimal] = mapped_column(Numeric(10, 3))
    search_radius: Mapped[Decimal] = mapped_column(Numeric(10, 3))
