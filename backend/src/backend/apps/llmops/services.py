from advanced_alchemy.extensions.litestar import repository, service
from sqlalchemy.ext.asyncio import AsyncSession

from .models import RunModel, RunStatus

_JOB_PAIR_ERROR = "job_type and job_id must be both set or both omitted"


class RunService(service.SQLAlchemyAsyncRepositoryService[RunModel]):
    class Repo(repository.SQLAlchemyAsyncRepository[RunModel]):
        model_type = RunModel

    repository_type = Repo


async def create_run(
    session: AsyncSession,
    *,
    job_type: str | None = None,
    job_id: int | None = None,
    feature: str | None = None,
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
    if (job_type is None) != (job_id is None):
        raise ValueError(_JOB_PAIR_ERROR)

    run = RunModel(
        job_type=job_type,
        job_id=job_id,
        feature=feature,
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
