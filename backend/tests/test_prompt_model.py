import pytest
from sqlalchemy.exc import IntegrityError

from backend.apps.llmops.models import PromptModel


async def test_prompt_model_create_and_get(db_sessionmaker) -> None:
    async with db_sessionmaker() as session:
        prompt = PromptModel(
            agent_name="menu_extractor",
            version=1,
            content="Extract menu items",
        )
        session.add(prompt)
        await session.commit()
        prompt_id = prompt.id

    async with db_sessionmaker() as session:
        fetched = await session.get(PromptModel, prompt_id)

    assert fetched is not None
    assert fetched.id == prompt_id
    assert fetched.agent_name == "menu_extractor"
    assert fetched.version == 1
    assert fetched.content == "Extract menu items"


async def test_prompt_model_requires_agent_name(db_sessionmaker) -> None:
    async with db_sessionmaker() as session:
        prompt = PromptModel(
            agent_name=None,  # type: ignore[arg-type]
            version=1,
            content="content",
        )
        session.add(prompt)
        with pytest.raises(IntegrityError):
            await session.commit()
        await session.rollback()


async def test_prompt_model_requires_version(db_sessionmaker) -> None:
    async with db_sessionmaker() as session:
        prompt = PromptModel(
            agent_name="menu_extractor",
            version=None,  # type: ignore[arg-type]
            content="content",
        )
        session.add(prompt)
        with pytest.raises(IntegrityError):
            await session.commit()
        await session.rollback()


async def test_prompt_model_requires_content(db_sessionmaker) -> None:
    async with db_sessionmaker() as session:
        prompt = PromptModel(
            agent_name="menu_extractor",
            version=1,
            content=None,  # type: ignore[arg-type]
        )
        session.add(prompt)
        with pytest.raises(IntegrityError):
            await session.commit()
        await session.rollback()


async def test_prompt_model_unique_agent_name_version(db_sessionmaker) -> None:
    async with db_sessionmaker() as session:
        session.add(
            PromptModel(
                agent_name="menu_extractor",
                version=1,
                content="v1",
            )
        )
        await session.commit()

    async with db_sessionmaker() as session:
        session.add(
            PromptModel(
                agent_name="menu_extractor",
                version=1,
                content="duplicate",
            )
        )
        with pytest.raises(IntegrityError):
            await session.commit()
        await session.rollback()


async def test_prompt_model_allows_multiple_versions_per_agent(db_sessionmaker) -> None:
    async with db_sessionmaker() as session:
        prompt_v1 = PromptModel(agent_name="macro_resolver", version=1, content="v1")
        prompt_v2 = PromptModel(agent_name="macro_resolver", version=2, content="v2")
        session.add_all([prompt_v1, prompt_v2])
        await session.commit()

        assert prompt_v1.id is not None
        assert prompt_v2.id is not None
        assert prompt_v1.id != prompt_v2.id
