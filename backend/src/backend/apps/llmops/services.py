from advanced_alchemy.extensions.litestar import repository, service
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .models import PromptModel, RunModel, RunStatus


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


async def create_run(
    session: AsyncSession,
    *,
    prompt_id: int,
    job_type: str,
    job_id: int,
    stage: str,
    attempt: int,
    model: str,
    input_json: dict[str, object] | None = None,
    output_json: dict[str, object] | None = None,
    latency_ms: int | None = None,
    status: RunStatus,
    error_message: str | None = None,
    confidence: float | None = None,
) -> RunModel:
    run = RunModel(
        prompt_id=prompt_id,
        job_type=job_type,
        job_id=job_id,
        stage=stage,
        attempt=attempt,
        model=model,
        input_json=input_json,
        output_json=output_json,
        latency_ms=latency_ms,
        status=status,
        error_message=error_message,
        confidence=confidence,
    )
    session.add(run)
    if session.in_transaction():
        await session.flush()
    else:
        await session.commit()
    return run
