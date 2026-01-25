from advanced_alchemy.extensions.litestar import repository, service
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .models import PromptModel, RunModel


class PromptService(service.SQLAlchemyAsyncRepositoryService[PromptModel]):
    class Repo(repository.SQLAlchemyAsyncRepository[PromptModel]):
        model_type = PromptModel

    repository_type = Repo


class RunService(service.SQLAlchemyAsyncRepositoryService[RunModel]):
    class Repo(repository.SQLAlchemyAsyncRepository[RunModel]):
        model_type = RunModel

    repository_type = Repo


class PromptNotFoundError(LookupError):
    def __init__(self, agent_name: str, version: int) -> None:
        super().__init__(f"Prompt for {agent_name} v{version} not found.")


async def get_prompt(
    session: AsyncSession,
    *,
    agent_name: str,
    version: int,
) -> PromptModel:
    stmt = select(PromptModel).where(
        PromptModel.agent_name == agent_name,
        PromptModel.version == version,
    )
    result = await session.execute(stmt)
    prompt = result.scalar_one_or_none()
    if prompt is None:
        raise PromptNotFoundError(agent_name, version)
    return prompt
