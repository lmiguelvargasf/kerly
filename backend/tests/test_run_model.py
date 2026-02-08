import pytest
from sqlalchemy.exc import IntegrityError

from backend.apps.llmops.models import RunModel, RunStatus


async def test_run_model_create_and_get(db_sessionmaker) -> None:
    async with db_sessionmaker() as session:
        run = RunModel(
            job_type="macro_sync_job",
            job_id=123,
            feature=None,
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

    async with db_sessionmaker() as session:
        fetched = await session.get(RunModel, run_id)

    assert fetched is not None
    assert fetched.id == run_id
    assert fetched.job_type == "macro_sync_job"
    assert fetched.job_id == 123
    assert fetched.feature is None
    assert fetched.stage == "resolve"
    assert fetched.attempt == 1
    assert fetched.model == "gemini-2.0"
    assert fetched.input_json == {"menu_item_id": 1}
    assert fetched.output_json == {"protein_g": 10.0}
    assert fetched.latency_ms == 250
    assert fetched.status == RunStatus.SUCCESS
    assert fetched.error_message is None
    assert fetched.confidence == 0.9


async def test_run_model_requires_job_pair(db_sessionmaker) -> None:
    async with db_sessionmaker() as session:
        run = RunModel(
            job_type=None,
            job_id=1,
            stage="s",
            attempt=1,
            model="m",
            status=RunStatus.SUCCESS,
        )
        session.add(run)
        with pytest.raises(IntegrityError):
            await session.commit()
        await session.rollback()


async def test_run_model_allows_null_job_pair(db_sessionmaker) -> None:
    async with db_sessionmaker() as session:
        run = RunModel(
            job_type=None,
            job_id=None,
            feature=None,
            stage="s",
            attempt=1,
            model="m",
            status=RunStatus.SUCCESS,
        )
        session.add(run)
        await session.commit()


async def test_run_model_allows_feature_with_null_job_pair(db_sessionmaker) -> None:
    async with db_sessionmaker() as session:
        run = RunModel(
            job_type=None,
            job_id=None,
            feature="meal_recommendation",
            stage="recommend",
            attempt=1,
            model="gemini-3-flash-preview",
            status=RunStatus.SUCCESS,
        )
        session.add(run)
        await session.commit()
        run_id = run.id

    async with db_sessionmaker() as session:
        fetched = await session.get(RunModel, run_id)

    assert fetched is not None
    assert fetched.feature == "meal_recommendation"


async def test_run_model_unique_job_stage_attempt(db_sessionmaker) -> None:
    async with db_sessionmaker() as session:
        session.add(
            RunModel(
                job_type="macro_sync_job",
                job_id=123,
                stage="resolve",
                attempt=1,
                model="gemini-2.0",
                status=RunStatus.SUCCESS,
            )
        )
        await session.commit()

    async with db_sessionmaker() as session:
        session.add(
            RunModel(
                job_type="macro_sync_job",
                job_id=123,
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
        run = RunModel(
            job_type="macro_sync_job",
            job_id=42,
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
        run = RunModel(
            job_type="macro_sync_job",
            job_id=1001,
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
        run = RunModel(
            job_type="macro_sync_job",
            job_id=1002,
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
        run_low = RunModel(
            job_type="macro_sync_job",
            job_id=1003,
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
            job_type="macro_sync_job",
            job_id=1004,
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
        run = RunModel(
            job_type="macro_sync_job",
            job_id=3_000_000_000,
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


@pytest.mark.parametrize(
    ("job_type", "job_id", "expected"),
    [
        ("MenuSyncJobModel", 1, "/admin/menu-sync-job/detail/1"),
        ("MacroSyncJobModel", 3, "/admin/macro-sync-job/detail/3"),
        ("menu_sync_job", 4, "/admin/menu-sync-job/detail/4"),
    ],
)
async def test_run_model_job_admin_url(job_type, job_id, expected) -> None:
    run = RunModel(
        job_type=job_type,
        job_id=job_id,
        stage="resolve",
        attempt=1,
        model="gemini-2.0",
        status=RunStatus.SUCCESS,
    )

    assert run.job_admin_url == expected


@pytest.mark.parametrize(
    ("job_type", "expected"),
    [
        ("MenuSyncJobModel", "Menu Sync Job"),
        ("menu_sync_job", "menu sync job"),
        ("MenuSyncJob", "Menu Sync Job"),
    ],
)
def test_run_model_normalize_job_label(job_type, expected) -> None:
    assert RunModel._normalize_job_label(job_type) == expected


@pytest.mark.parametrize(
    ("job_type", "job_id", "expected"),
    [
        (
            "MenuSyncJobModel",
            44,
            {
                "model": "Menu Sync Job",
                "identifier": "44",
                "label": "Menu Sync Job - 44",
                "url": "/admin/menu-sync-job/detail/44",
            },
        ),
        (
            "menu_sync_job",
            45,
            {
                "model": "menu sync job",
                "identifier": "45",
                "label": "menu sync job - 45",
                "url": "/admin/menu-sync-job/detail/45",
            },
        ),
    ],
)
def test_run_model_job_admin_link(job_type, job_id, expected) -> None:
    run = RunModel(
        job_type=job_type,
        job_id=job_id,
        stage="resolve",
        attempt=1,
        model="gemini-2.0",
        status=RunStatus.SUCCESS,
    )

    assert run.job_admin_link == expected


@pytest.mark.parametrize(
    ("job_type", "job_id"),
    [
        (None, None),
        ("MenuSyncJobModel", None),
        (None, 12),
    ],
)
def test_run_model_job_admin_link_none(job_type, job_id) -> None:
    run = RunModel(
        job_type=job_type,
        job_id=job_id,
        stage="resolve",
        attempt=1,
        model="gemini-2.0",
        status=RunStatus.SUCCESS,
    )

    assert run.job_admin_link is None
