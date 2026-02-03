import pytest

from backend.apps.venues.agents.menu_extractor.schemas import Menu, MenuItem


def test_menu_item_strips_name_and_description() -> None:
    item = MenuItem(
        position=0,
        name="  Burger  ",
        description="  Juicy  ",
        image_url=None,
        price=None,
        calories=None,
        protein_g=None,
        carbs_g=None,
        fat_g=None,
        categories=None,
    )

    assert item.name == "Burger"
    assert item.description == "Juicy"

    empty_description = MenuItem(
        position=1,
        name="Fries",
        description="   ",
        image_url=None,
        price=None,
        calories=None,
        protein_g=None,
        carbs_g=None,
        fat_g=None,
        categories=None,
    )

    assert empty_description.description is None


def test_menu_confidence_defaults_to_zero_when_empty() -> None:
    menu = Menu(items=[])

    assert menu.confidence == 0.0


def test_menu_confidence_preserves_provided_value() -> None:
    menu = Menu(
        items=[
            MenuItem(
                position=0,
                name="Burger",
                description=None,
                image_url=None,
                price=12.0,
                calories=None,
                protein_g=None,
                carbs_g=None,
                fat_g=None,
                categories=None,
            )
        ],
        confidence=0.95,
    )

    assert menu.confidence == 0.95


def test_menu_confidence_uses_heuristic() -> None:
    menu = Menu(
        items=[
            MenuItem(
                position=0,
                name="Burger",
                description="Juicy",
                image_url=None,
                price=12.0,
                calories=None,
                protein_g=None,
                carbs_g=None,
                fat_g=None,
                categories=["entrees"],
            ),
            MenuItem(
                position=1,
                name="Salad",
                description=None,
                image_url=None,
                price=None,
                calories=None,
                protein_g=None,
                carbs_g=None,
                fat_g=None,
                categories=None,
            ),
        ]
    )

    # items_count_signal = min(1, 2/20) = 0.1
    # price coverage = 1/2 = 0.5
    # description coverage = 1/2 = 0.5
    # category coverage = 1/2 = 0.5
    # macro coverage = 0
    expected = 0.35 * 0.1 + 0.25 * 0.5 + 0.15 * 0.5 + 0.15 * 0.5 + 0.10 * 0.0

    assert menu.confidence == pytest.approx(expected)


def test_menu_confidence_caps_short_names() -> None:
    menu = Menu(
        items=[
            MenuItem(
                position=index,
                name="AA",
                description=None,
                image_url=None,
                price=10.0,
                calories=None,
                protein_g=None,
                carbs_g=None,
                fat_g=None,
                categories=None,
            )
            for index in range(10)
        ]
    )

    assert menu.confidence == 0.3
