from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from backend.apps.venues.models import MenuItemMacroStatus, MenuItemModel, VenueModel

from .constants import MealType
from .geo import bounding_box, haversine_distance_m
from .scoring import score_candidate


@dataclass(slots=True)
class Candidate:
    menu_item: MenuItemModel
    venue: VenueModel
    distance_m: float
    score: float


def _where_longitude_in_bbox(*, min_lng: float, max_lng: float) -> ColumnElement[bool]:
    if min_lng <= max_lng:
        return VenueModel.longitude.between(min_lng, max_lng)
    return (VenueModel.longitude >= min_lng) | (VenueModel.longitude <= max_lng)


async def list_candidates_within_radius(
    *,
    session: AsyncSession,
    latitude: float,
    longitude: float,
    radius_m: float,
    limit_candidates: int,
    meal_type: MealType | None,
) -> list[Candidate]:
    bbox = bounding_box(latitude=latitude, longitude=longitude, radius_m=radius_m)

    stmt = (
        select(MenuItemModel, VenueModel)
        .join(VenueModel, VenueModel.id == MenuItemModel.venue_id)
        .where(
            VenueModel.deleted_at.is_(None),
            VenueModel.latitude.isnot(None),
            VenueModel.longitude.isnot(None),
            VenueModel.latitude.between(bbox.min_lat, bbox.max_lat),
            _where_longitude_in_bbox(min_lng=bbox.min_lng, max_lng=bbox.max_lng),
            MenuItemModel.calories.isnot(None),
            MenuItemModel.protein_g.isnot(None),
            MenuItemModel.carbs_g.isnot(None),
            MenuItemModel.fat_g.isnot(None),
            MenuItemModel.macro_status.in_(
                [
                    MenuItemMacroStatus.COMPUTED,
                    MenuItemMacroStatus.VALIDATED,
                ]
            ),
        )
        .order_by(
            func.abs(VenueModel.latitude - latitude),
            func.abs(VenueModel.longitude - longitude),
            MenuItemModel.id,
        )
        .limit(limit_candidates)
    )

    rows = (await session.execute(stmt)).all()

    candidates: list[Candidate] = []
    for menu_item, venue in rows:
        if venue.latitude is None or venue.longitude is None:
            continue
        if (
            menu_item.calories is None
            or menu_item.protein_g is None
            or menu_item.carbs_g is None
            or menu_item.fat_g is None
        ):
            continue

        distance_m = haversine_distance_m(
            latitude_1=latitude,
            longitude_1=longitude,
            latitude_2=float(venue.latitude),
            longitude_2=float(venue.longitude),
        )
        if distance_m > radius_m:
            continue

        score = score_candidate(
            calories=menu_item.calories,
            protein_g=menu_item.protein_g,
            fat_g=menu_item.fat_g,
            distance_m=distance_m,
            meal_type=meal_type,
        )
        candidates.append(
            Candidate(
                menu_item=menu_item,
                venue=venue,
                distance_m=distance_m,
                score=score,
            )
        )

    candidates.sort(
        key=lambda candidate: (
            -candidate.score,
            -float(candidate.menu_item.protein_g or Decimal("0.0")),
            candidate.menu_item.id,
        )
    )
    return candidates
