from advanced_alchemy.extensions.litestar import repository, service

from .models import MenuItemModel, VenueModel


class VenueService(service.SQLAlchemyAsyncRepositoryService[VenueModel]):
    class Repo(repository.SQLAlchemyAsyncRepository[VenueModel]):
        model_type = VenueModel

    repository_type = Repo


class MenuItemService(service.SQLAlchemyAsyncRepositoryService[MenuItemModel]):
    class Repo(repository.SQLAlchemyAsyncRepository[MenuItemModel]):
        model_type = MenuItemModel

    repository_type = Repo
