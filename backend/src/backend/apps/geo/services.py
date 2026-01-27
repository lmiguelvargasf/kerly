from advanced_alchemy.extensions.litestar import repository, service

from .models import SearchRegionModel


class SearchRegionService(service.SQLAlchemyAsyncRepositoryService[SearchRegionModel]):
    class Repo(repository.SQLAlchemyAsyncRepository[SearchRegionModel]):
        model_type = SearchRegionModel

    repository_type = Repo
