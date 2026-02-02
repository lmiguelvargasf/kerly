from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.apps.llmops.models import RunModel, RunStatus
from backend.apps.llmops.services import create_run


async def test_create_run_success(db_session: AsyncSession) -> None:
    # Test
    run = await create_run(
        db_session,
        job_type="test_job",
        job_id=123,
        stage="test_stage",
        attempt=1,
        model="gpt-4",
        input_json={"key": "input"},
        output_json={"key": "output"},
        latency_ms=100,
        status=RunStatus.SUCCESS,
        confidence=0.95,
    )

    assert run.id is not None
    assert run.job_id == 123
    assert run.status == RunStatus.SUCCESS
    assert run.confidence == 0.95

    # Verify persistence
    stmt = select(RunModel).where(RunModel.id == run.id)
    persisted = await db_session.scalar(stmt)
    assert persisted is not None
    assert persisted.job_type == "test_job"
