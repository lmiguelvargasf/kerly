import pytest
from sqlalchemy.exc import IntegrityError

from backend.apps.meals.models import MacroEnrichmentJobModel, MacroEnrichmentJobStatus


async def test_macro_enrichment_job_defaults(db_sessionmaker) -> None:
    async with db_sessionmaker() as session:
        job = MacroEnrichmentJobModel(
            target_type="menu_item",
            target_id=1,
            resolve_model="gemini-2.0",
            apply_threshold=0.75,
        )
        session.add(job)
        await session.commit()
        job_id = job.id

    async with db_sessionmaker() as session:
        fetched = await session.get(MacroEnrichmentJobModel, job_id)

    assert fetched is not None
    assert fetched.target_type == "menu_item"
    assert fetched.target_id == 1
    assert fetched.status == MacroEnrichmentJobStatus.resolving
    assert fetched.resolve_attempts == 0
    assert fetched.apply_attempts == 0
    assert fetched.resolved_payload == {}
    assert fetched.resolved_at is None
    assert fetched.applied_at is None
    assert fetched.last_error is None


async def test_macro_enrichment_job_requires_apply_threshold(db_sessionmaker) -> None:
    async with db_sessionmaker() as session:
        job = MacroEnrichmentJobModel(
            target_type="menu_item",
            target_id=2,
            resolve_model="gemini-2.0",
        )
        session.add(job)
        with pytest.raises(IntegrityError):
            await session.commit()
        await session.rollback()


async def test_macro_enrichment_job_defaults_resolve_model(db_sessionmaker) -> None:
    async with db_sessionmaker() as session:
        job = MacroEnrichmentJobModel(
            target_type="menu_item",
            target_id=3,
            apply_threshold=0.5,
        )
        session.add(job)
        await session.commit()
        job_id = job.id

    async with db_sessionmaker() as session:
        fetched = await session.get(MacroEnrichmentJobModel, job_id)

    assert fetched is not None
    assert fetched.resolve_model == ""


async def test_macro_enrichment_job_allows_empty_payload_lists(db_sessionmaker) -> None:
    async with db_sessionmaker() as session:
        job = MacroEnrichmentJobModel(
            target_type="menu_item",
            target_id=4,
            resolve_model="gemini-2.0",
            apply_threshold=0.6,
            status=MacroEnrichmentJobStatus.resolved,
            resolved_payload={
                "calories": 120.0,
                "protein_g": 10.0,
                "carbs_g": 15.0,
                "fat_g": 2.5,
                "confidence": 0.5,
                "warnings": [],
                "sources": [],
                "serving_basis": "per_item",
            },
        )
        session.add(job)
        await session.commit()
        job_id = job.id

    async with db_sessionmaker() as session:
        fetched = await session.get(MacroEnrichmentJobModel, job_id)

    assert fetched is not None
    assert fetched.resolved_payload["warnings"] == []
    assert fetched.resolved_payload["sources"] == []
