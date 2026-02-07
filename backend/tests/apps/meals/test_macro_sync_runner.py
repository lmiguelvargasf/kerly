from contextlib import asynccontextmanager
from typing import cast

from backend.apps.meals.agents.macro_resolver.agent import MacroResolverAgent
from backend.apps.meals.agents.macro_resolver.schemas import MenuItemMacros
from backend.apps.meals.macro_sync.runner import run_macro_sync_for_menu_item
from backend.apps.meals.models import (
    MacroSyncFailedStage,
    MacroSyncJobStatus,
)
from backend.apps.venues.models import (
    MenuItemMacroStatus,
    MenuItemModel,
    VenueCategory,
    VenueModel,
)


class _DummyRun:
    confidence: float | None

    def __init__(self) -> None:
        self.confidence = None

    def merge_io(
        self,
        *,
        input_updates: dict[str, object] | None = None,
        output_updates: dict[str, object] | None = None,
    ) -> None:
        _ = input_updates
        _ = output_updates


class _StubMacroAgent:
    def __init__(self, macros: MenuItemMacros) -> None:
        self._macros = macros

    @asynccontextmanager
    async def track_run(self, **_: object):
        yield _DummyRun()

    async def resolve(self, *_: object, **__: object) -> MenuItemMacros:
        return self._macros


async def test_macro_sync_for_menu_item_persists_macros_when_confident(
    db_sessionmaker,
) -> None:
    async with db_sessionmaker() as session:
        venue = VenueModel(
            yelp_id="macro-runner-ready",
            name="Runner Ready",
            category=VenueCategory.RESTAURANT,
            menu_items_ready_for_macro_sync=True,
        )
        session.add(venue)
        await session.flush()

        item = MenuItemModel(
            venue_id=venue.id,
            position=0,
            name="Chicken Bowl",
            description="Chicken, rice, and vegetables",
            macro_status=MenuItemMacroStatus.PENDING,
        )
        session.add(item)
        await session.commit()
        menu_item_id = item.id

    macros = MenuItemMacros(
        calories=620,
        protein_g=38,
        carbs_g=62,
        fat_g=22,
        confidence=0.82,
        thought_process="Estimated from similar dishes.",
    )

    async with db_sessionmaker() as session:
        result = await run_macro_sync_for_menu_item(
            menu_item_id,
            session=session,
            min_confidence=0.60,
            agent=cast(MacroResolverAgent, _StubMacroAgent(macros)),
        )

    assert result is not None
    assert result.synced
    assert result.job.status == MacroSyncJobStatus.SYNCED

    async with db_sessionmaker() as session:
        refreshed = await session.get(MenuItemModel, menu_item_id)

    assert refreshed is not None
    assert refreshed.macro_status == MenuItemMacroStatus.COMPUTED
    assert refreshed.calories == 620
    assert float(refreshed.protein_g) == 38.0
    assert float(refreshed.carbs_g) == 62.0
    assert float(refreshed.fat_g) == 22.0


async def test_macro_sync_for_menu_item_marks_failed_on_low_confidence(
    db_sessionmaker,
) -> None:
    async with db_sessionmaker() as session:
        venue = VenueModel(
            yelp_id="macro-runner-low-confidence",
            name="Runner Low Confidence",
            category=VenueCategory.RESTAURANT,
            menu_items_ready_for_macro_sync=True,
        )
        session.add(venue)
        await session.flush()

        item = MenuItemModel(
            venue_id=venue.id,
            position=0,
            name="Mystery Bowl",
            description="Unknown composition",
            macro_status=MenuItemMacroStatus.PENDING,
        )
        session.add(item)
        await session.commit()
        menu_item_id = item.id

    low_confidence_macros = MenuItemMacros(
        calories=500,
        protein_g=25,
        carbs_g=60,
        fat_g=18,
        confidence=0.25,
        thought_process="Very uncertain estimate.",
    )

    async with db_sessionmaker() as session:
        result = await run_macro_sync_for_menu_item(
            menu_item_id,
            session=session,
            min_confidence=0.60,
            agent=cast(MacroResolverAgent, _StubMacroAgent(low_confidence_macros)),
        )

    assert result is not None
    assert not result.synced
    assert result.job.status == MacroSyncJobStatus.FAILED
    assert result.job.failed_stage == MacroSyncFailedStage.SYNC

    async with db_sessionmaker() as session:
        refreshed = await session.get(MenuItemModel, menu_item_id)

    assert refreshed is not None
    assert refreshed.macro_status == MenuItemMacroStatus.FAILED


async def test_macro_sync_for_menu_item_skips_when_not_ready(db_sessionmaker) -> None:
    async with db_sessionmaker() as session:
        venue = VenueModel(
            yelp_id="macro-runner-not-ready",
            name="Runner Not Ready",
            category=VenueCategory.RESTAURANT,
            menu_items_ready_for_macro_sync=False,
        )
        session.add(venue)
        await session.flush()

        item = MenuItemModel(
            venue_id=venue.id,
            position=0,
            name="Pending Item",
            macro_status=MenuItemMacroStatus.PENDING,
        )
        session.add(item)
        await session.commit()
        menu_item_id = item.id

    async with db_sessionmaker() as session:
        result = await run_macro_sync_for_menu_item(
            menu_item_id,
            session=session,
        )

    assert result is None
