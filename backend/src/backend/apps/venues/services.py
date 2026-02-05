from advanced_alchemy.extensions.litestar import repository, service
from sqlalchemy import select

from backend.apps.geo.models import SearchRegionModel

from .models import MenuItemModel, VenueModel


class VenueService(service.SQLAlchemyAsyncRepositoryService[VenueModel]):
    class Repo(repository.SQLAlchemyAsyncRepository[VenueModel]):
        model_type = VenueModel

    repository_type = Repo

    async def list_by_region(
        self,
        region: SearchRegionModel,
        *,
        limit: int | None = None,
        offset: int | None = None,
    ) -> list[VenueModel]:
        min_lat = float(region.min_lat)
        max_lat = float(region.max_lat)
        min_lng = float(region.min_lng)
        max_lng = float(region.max_lng)

        stmt = (
            select(VenueModel)
            .where(
                VenueModel.deleted_at.is_(None),
                VenueModel.latitude.isnot(None),
                VenueModel.longitude.isnot(None),
                VenueModel.latitude.between(min_lat, max_lat),
                VenueModel.longitude.between(min_lng, max_lng),
            )
            .order_by(VenueModel.id)
        )
        if offset is not None:
            stmt = stmt.offset(offset)
        if limit is not None:
            stmt = stmt.limit(limit)

        result = await self.repository.session.execute(stmt)
        return list(result.scalars())


class MenuItemService(service.SQLAlchemyAsyncRepositoryService[MenuItemModel]):
    class Repo(repository.SQLAlchemyAsyncRepository[MenuItemModel]):
        model_type = MenuItemModel

    repository_type = Repo
