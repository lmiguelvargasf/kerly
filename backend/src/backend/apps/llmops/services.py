from advanced_alchemy.extensions.litestar import repository, service

from .models import PromptModel, RunModel


class PromptService(service.SQLAlchemyAsyncRepositoryService[PromptModel]):
    class Repo(repository.SQLAlchemyAsyncRepository[PromptModel]):
        model_type = PromptModel

    repository_type = Repo


class RunService(service.SQLAlchemyAsyncRepositoryService[RunModel]):
    class Repo(repository.SQLAlchemyAsyncRepository[RunModel]):
        model_type = RunModel

    repository_type = Repo
