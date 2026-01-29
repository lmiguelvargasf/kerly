import pytest
from sqlalchemy.exc import IntegrityError, InvalidRequestError
from sqlalchemy.orm import selectinload

from backend.apps.llmops.models import PromptModel, RunModel, RunStatus


async def test_run_model_create_and_get(db_sessionmaker) -> None:
    async with db_sessionmaker() as session:
        prompt = PromptModel(
            agent_name="macro_resolver",
            version=1,
            content="Resolve macros",
        )
        session.add(prompt)
        await session.flush()

        run = RunModel(
            job_type="macro_enrichment_job",
            job_id=123,
            prompt=prompt,
            stage="resolve",
            attempt=1,
            model="gemini-2.0",
            input_json={"menu_item_id": 1},
            output_json={"protein_g": 10.0},
            latency_ms=250,
            status=RunStatus.SUCCESS,
            error_message=None,
            confidence=0.9,
        )
        session.add(run)
        await session.commit()

        run_id = run.id
        prompt_id = prompt.id

    async with db_sessionmaker() as session:
        fetched = await session.get(RunModel, run_id)

    assert fetched is not None
    assert fetched.id == run_id
    assert fetched.job_type == "macro_enrichment_job"
    assert fetched.job_id == 123
    assert fetched.prompt_id == prompt_id
    assert fetched.stage == "resolve"
    assert fetched.attempt == 1
    assert fetched.model == "gemini-2.0"
    assert fetched.input_json == {"menu_item_id": 1}
    assert fetched.output_json == {"protein_g": 10.0}
    assert fetched.latency_ms == 250
    assert fetched.status == RunStatus.SUCCESS
    assert fetched.error_message is None
    assert fetched.confidence == 0.9


async def test_run_model_prompt_relationship_requires_eager_loading(
    db_sessionmaker,
) -> None:
    async with db_sessionmaker() as session:
        prompt = PromptModel(
            agent_name="menu_extractor",
            version=1,
            content="Extract",
        )
        run = RunModel(
            job_type="menu_ingestion_job",
            job_id=555,
            prompt=prompt,
            stage="extract",
            attempt=1,
            model="gemini-2.0",
            status=RunStatus.SUCCESS,
        )
        session.add_all([prompt, run])
        await session.commit()
        run_id = run.id

    async with db_sessionmaker() as session:
        fetched = await session.get(RunModel, run_id)
        assert fetched is not None
        with pytest.raises(InvalidRequestError):
            _ = fetched.prompt

    async with db_sessionmaker() as session:
        stmt = (selectinload(RunModel.prompt),)
        fetched_loaded = await session.get(
            RunModel,
            run_id,
            options=stmt,
        )

    assert fetched_loaded is not None
    assert fetched_loaded.prompt.agent_name == "menu_extractor"


async def test_run_model_requires_job_type(db_sessionmaker) -> None:
    async with db_sessionmaker() as session:
        prompt = PromptModel(agent_name="a", version=1, content="c")
        session.add(prompt)
        await session.flush()

        run = RunModel(
            job_type=None,
            job_id=1,
            prompt_id=prompt.id,
            stage="s",
            attempt=1,
            model="m",
            status=RunStatus.SUCCESS,
        )
        session.add(run)
        with pytest.raises(IntegrityError):
            await session.commit()
        await session.rollback()


async def test_run_model_requires_prompt_id(db_sessionmaker) -> None:
    async with db_sessionmaker() as session:
        run = RunModel(
            job_type="macro_enrichment_job",
            job_id=1,
            prompt_id=None,
            stage="resolve",
            attempt=1,
            model="m",
            status=RunStatus.SUCCESS,
        )
        session.add(run)
        with pytest.raises(IntegrityError):
            await session.commit()
        await session.rollback()


async def test_run_model_unique_job_stage_attempt(db_sessionmaker) -> None:
    async with db_sessionmaker() as session:
        prompt = PromptModel(agent_name="macro_resolver", version=1, content="v1")
        session.add(prompt)
        await session.flush()

        session.add(
            RunModel(
                job_type="macro_enrichment_job",
                job_id=123,
                prompt_id=prompt.id,
                stage="resolve",
                attempt=1,
                model="gemini-2.0",
                status=RunStatus.SUCCESS,
            )
        )
        await session.commit()

    async with db_sessionmaker() as session:
        prompt2 = PromptModel(agent_name="macro_resolver", version=2, content="v2")
        session.add(prompt2)
        await session.flush()

        session.add(
            RunModel(
                job_type="macro_enrichment_job",
                job_id=123,
                prompt_id=prompt2.id,
                stage="resolve",
                attempt=1,
                model="gemini-2.0",
                status=RunStatus.SUCCESS,
            )
        )
        with pytest.raises(IntegrityError):
            await session.commit()
        await session.rollback()


async def test_run_model_allows_nullables(db_sessionmaker) -> None:
    async with db_sessionmaker() as session:
        prompt = PromptModel(agent_name="macro_resolver", version=1, content="v1")
        session.add(prompt)
        await session.flush()

        run = RunModel(
            job_type="macro_enrichment_job",
            job_id=42,
            prompt_id=prompt.id,
            stage="resolve",
            attempt=1,
            model="gemini-2.0",
            input_json=None,
            output_json=None,
            latency_ms=None,
            status=RunStatus.ERROR,
            error_message=None,
            confidence=None,
        )
        session.add(run)
        await session.commit()
        run_id = run.id

    async with db_sessionmaker() as session:
        fetched = await session.get(RunModel, run_id)

    assert fetched is not None
    assert fetched.input_json is None
    assert fetched.output_json is None
    assert fetched.latency_ms is None
    assert fetched.status == RunStatus.ERROR
    assert fetched.error_message is None
    assert fetched.confidence is None


async def test_run_model_enforces_attempt_positive(db_sessionmaker) -> None:
    async with db_sessionmaker() as session:
        prompt = PromptModel(agent_name="macro_resolver", version=1, content="v1")
        session.add(prompt)
        await session.flush()

        run = RunModel(
            job_type="macro_enrichment_job",
            job_id=1001,
            prompt_id=prompt.id,
            stage="resolve",
            attempt=0,
            model="gemini-2.0",
            status=RunStatus.SUCCESS,
        )
        session.add(run)
        with pytest.raises(IntegrityError):
            await session.commit()
        await session.rollback()


async def test_run_model_enforces_latency_non_negative(db_sessionmaker) -> None:
    async with db_sessionmaker() as session:
        prompt = PromptModel(agent_name="macro_resolver", version=1, content="v1")
        session.add(prompt)
        await session.flush()

        run = RunModel(
            job_type="macro_enrichment_job",
            job_id=1002,
            prompt_id=prompt.id,
            stage="resolve",
            attempt=1,
            model="gemini-2.0",
            latency_ms=-1,
            status=RunStatus.SUCCESS,
        )
        session.add(run)
        with pytest.raises(IntegrityError):
            await session.commit()
        await session.rollback()


async def test_run_model_enforces_confidence_range(db_sessionmaker) -> None:
    async with db_sessionmaker() as session:
        prompt = PromptModel(agent_name="macro_resolver", version=1, content="v1")
        session.add(prompt)
        await session.flush()

        run_low = RunModel(
            job_type="macro_enrichment_job",
            job_id=1003,
            prompt_id=prompt.id,
            stage="resolve",
            attempt=1,
            model="gemini-2.0",
            status=RunStatus.SUCCESS,
            confidence=-0.1,
        )
        session.add(run_low)
        with pytest.raises(IntegrityError):
            await session.commit()
        await session.rollback()

        run_high = RunModel(
            job_type="macro_enrichment_job",
            job_id=1004,
            prompt_id=prompt.id,
            stage="resolve",
            attempt=1,
            model="gemini-2.0",
            status=RunStatus.SUCCESS,
            confidence=1.1,
        )
        session.add(run_high)
        with pytest.raises(IntegrityError):
            await session.commit()
        await session.rollback()


async def test_run_model_allows_pending_status_and_long_error_message(
    db_sessionmaker,
) -> None:
    long_error = "x" * 2048
    async with db_sessionmaker() as session:
        prompt = PromptModel(agent_name="macro_resolver", version=1, content="v1")
        session.add(prompt)
        await session.flush()

        run = RunModel(
            job_type="macro_enrichment_job",
            job_id=3_000_000_000,
            prompt_id=prompt.id,
            stage="resolve",
            attempt=1,
            model="gemini-2.0",
            status=RunStatus.PENDING,
            error_message=long_error,
            confidence=1.0,
        )
        session.add(run)
        await session.commit()
        run_id = run.id

    async with db_sessionmaker() as session:
        fetched = await session.get(RunModel, run_id)

    assert fetched is not None
    assert fetched.status == RunStatus.PENDING
    assert fetched.error_message == long_error
    assert fetched.job_id == 3_000_000_000
