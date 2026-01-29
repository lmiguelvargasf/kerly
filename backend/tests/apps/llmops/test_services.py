import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.apps.llmops.models import PromptModel, RunModel, RunStatus
from backend.apps.llmops.services import PromptNotFoundError, create_run, get_prompt


async def test_get_prompt_success(db_session: AsyncSession) -> None:
    # Setup
    prompt = PromptModel(
        agent_name="test_agent",
        version=1,
        content="test prompt content",
    )
    db_session.add(prompt)
    await db_session.commit()

    # Test
    fetched = await get_prompt(db_session, agent_name="test_agent", version=1)

    assert fetched.id == prompt.id
    assert fetched.content == "test prompt content"


async def test_get_prompt_not_found(db_session: AsyncSession) -> None:
    with pytest.raises(PromptNotFoundError) as exc:
        await get_prompt(db_session, agent_name="non_existent", version=1)

    assert "Prompt for non_existent v1 not found" in str(exc.value)


async def test_create_run_success(db_session: AsyncSession) -> None:
    # Setup prompt
    prompt = PromptModel(
        agent_name="test_agent",
        version=1,
        content="test prompt content",
    )
    db_session.add(prompt)
    await db_session.commit()

    # Test
    run = await create_run(
        db_session,
        prompt_id=prompt.id,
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
    assert run.prompt_id == prompt.id
    assert run.job_id == 123
    assert run.status == RunStatus.SUCCESS
    assert run.confidence == 0.95

    # Verify persistence
    stmt = select(RunModel).where(RunModel.id == run.id)
    persisted = await db_session.scalar(stmt)
    assert persisted is not None
    assert persisted.job_type == "test_job"
