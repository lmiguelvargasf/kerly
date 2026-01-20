from advanced_alchemy.extensions.litestar import repository, service

from .models import VenueModel


class VenueService(service.SQLAlchemyAsyncRepositoryService[VenueModel]):
    class Repo(repository.SQLAlchemyAsyncRepository[VenueModel]):
        model_type = VenueModel

    repository_type = Repo
