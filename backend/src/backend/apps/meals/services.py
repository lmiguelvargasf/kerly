from advanced_alchemy.extensions.litestar import repository, service

from .models import MacroEnrichmentJobModel


class MacroEnrichmentJobService(
    service.SQLAlchemyAsyncRepositoryService[MacroEnrichmentJobModel]
):
    class Repo(repository.SQLAlchemyAsyncRepository[MacroEnrichmentJobModel]):
        model_type = MacroEnrichmentJobModel

    repository_type = Repo
