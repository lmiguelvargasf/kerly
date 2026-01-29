import pytest
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.apps.llmops.decorators import trace_run
from backend.apps.llmops.models import PromptModel, RunModel, RunStatus


class MockResult(BaseModel):
    data: str
    confidence: float = 0.9


async def test_trace_run_captures_metadata(db_session: AsyncSession) -> None:
    # Setup prompt
    prompt = PromptModel(
        agent_name="test_agent",
        version=1,
        content="test prompt",
    )
    db_session.add(prompt)
    await db_session.commit()

    @trace_run(
        agent_name="test_agent", agent_version=1, stage="test", job_type="test_job"
    )
    async def decorated_func(session: AsyncSession, job_id: int, **kwargs):
        return MockResult(data="ok")

    # Execute
    result = await decorated_func(session=db_session, job_id=456)
    assert result.data == "ok"

    # Verify run was created
    stmt = select(RunModel).where(RunModel.job_id == 456)
    run = await db_session.scalar(stmt)
    assert run is not None
    assert run.status == RunStatus.SUCCESS
    assert run.prompt_id == prompt.id
    assert run.output_json == {"data": "ok", "confidence": 0.9}
    assert run.confidence == 0.9


async def test_trace_run_handles_errors(db_session: AsyncSession) -> None:
    # Setup prompt
    prompt = PromptModel(
        agent_name="test_agent",
        version=1,
        content="test prompt",
    )
    db_session.add(prompt)
    await db_session.commit()

    @trace_run(agent_name="test_agent", agent_version=1)
    async def error_func(session: AsyncSession, job_id: int, **kwargs):
        raise ValueError("Something went wrong")  # noqa: TRY003

    # Execute and expect fail
    with pytest.raises(ValueError, match="Something went wrong"):
        await error_func(session=db_session, job_id=789)

    # Verify run error status
    stmt = select(RunModel).where(RunModel.job_id == 789)
    run = await db_session.scalar(stmt)
    assert run is not None
    assert run.status == RunStatus.ERROR
    assert run.error_message is not None
    assert "ValueError: Something went wrong" in run.error_message


async def test_trace_run_skips_without_session_or_job_id(
    db_session: AsyncSession,
) -> None:
    @trace_run(agent_name="any", agent_version=1)
    async def simple_func(**kwargs):
        return "done"

    # Execute without session/job_id
    result = await simple_func()
    assert result == "done"

    # Verify no runs were created
    stmt = select(RunModel)
    runs = (await db_session.execute(stmt)).all()
    assert len(runs) == 0


async def test_trace_run_injects_prompt(db_session: AsyncSession) -> None:
    # Setup prompt
    prompt = PromptModel(
        agent_name="test_agent",
        version=1,
        content="test prompt content",
    )
    db_session.add(prompt)
    await db_session.commit()

    received_prompt = None

    @trace_run(agent_name="test_agent", agent_version=1)
    async def check_prompt_func(
        session: AsyncSession,
        job_id: int,
        prompt: PromptModel | None = None,
        **kwargs,
    ):
        nonlocal received_prompt
        received_prompt = prompt
        return "ok"

    # Execute
    await check_prompt_func(session=db_session, job_id=101)

    assert received_prompt is not None
    assert received_prompt.id == prompt.id
    assert received_prompt.content == "test prompt content"


async def test_trace_run_handles_missing_prompt(db_session: AsyncSession) -> None:
    @trace_run(agent_name="non_existent", agent_version=1)
    async def some_func(session: AsyncSession, job_id: int, **kwargs):
        return "no prompt"

    # Should execute function normally even if prompt is missing
    result = await some_func(session=db_session, job_id=202)
    assert result == "no prompt"

    # Verify no run was created (because prompt lookup failed)
    stmt = select(RunModel).where(RunModel.job_id == 202)
    run = await db_session.scalar(stmt)
    assert run is None


async def test_trace_run_logs_tuple_base_model_and_model(
    db_session: AsyncSession,
) -> None:
    prompt = PromptModel(
        agent_name="test_agent",
        version=1,
        content="test prompt",
    )
    db_session.add(prompt)
    await db_session.commit()

    @trace_run(agent_name="test_agent", agent_version=1, job_type="test_job")
    async def tuple_model_func(session: AsyncSession, job_id: int, **kwargs):
        return MockResult(data="ok"), "gpt-4"

    await tuple_model_func(session=db_session, job_id=303)

    stmt = select(RunModel).where(RunModel.job_id == 303)
    run = await db_session.scalar(stmt)
    assert run is not None
    assert run.model == "gpt-4"
    assert run.output_json == {"data": "ok", "confidence": 0.9}


async def test_trace_run_logs_tuple_dict_and_model(db_session: AsyncSession) -> None:
    prompt = PromptModel(
        agent_name="test_agent",
        version=1,
        content="test prompt",
    )
    db_session.add(prompt)
    await db_session.commit()

    @trace_run(agent_name="test_agent", agent_version=1, job_type="test_job")
    async def tuple_dict_func(session: AsyncSession, job_id: int, **kwargs):
        return {"data": "ok", "confidence": 0.5}, "gpt-4"

    await tuple_dict_func(session=db_session, job_id=304)

    stmt = select(RunModel).where(RunModel.job_id == 304)
    run = await db_session.scalar(stmt)
    assert run is not None
    assert run.model == "gpt-4"
    assert run.output_json == {"data": "ok", "confidence": 0.5}


async def test_trace_run_filters_input_json(db_session: AsyncSession) -> None:
    prompt = PromptModel(
        agent_name="test_agent",
        version=1,
        content="test prompt",
    )
    db_session.add(prompt)
    await db_session.commit()

    @trace_run(agent_name="test_agent", agent_version=1, job_type="test_job")
    async def input_func(session: AsyncSession, job_id: int, attempt: int, **kwargs):
        return MockResult(data="ok")

    await input_func(
        session=db_session,
        job_id=305,
        attempt=2,
        venue_snapshot={"name": "Venue", "phone": None},
        item_snapshot={"name": "Item", "tags": ["a", "b"]},
        non_json={"nope"},
        extra_flag=True,
    )

    stmt = select(RunModel).where(RunModel.job_id == 305)
    run = await db_session.scalar(stmt)
    assert run is not None
    assert run.input_json == {
        "job_id": 305,
        "attempt": 2,
        "venue_snapshot": {"name": "Venue", "phone": None},
        "item_snapshot": {"name": "Item", "tags": ["a", "b"]},
        "extra_flag": True,
    }
