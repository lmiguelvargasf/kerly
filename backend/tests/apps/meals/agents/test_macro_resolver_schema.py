import pytest
from pydantic import ValidationError

from backend.apps.meals.agents.macro_resolver.schemas import (
    MenuItemMacros,
    normalize_macro_payload,
)


def test_menu_item_macros_defaults() -> None:
    macros = MenuItemMacros(
        calories=640.0,
        protein_g=32.0,
        carbs_g=58.0,
        fat_g=24.0,
        confidence=0.72,
    )

    assert macros.warnings == []
    assert macros.errors == []
    assert macros.sources == []
    assert macros.serving_basis == "per_item"


def test_menu_item_macros_rejects_negative_values() -> None:
    with pytest.raises(ValidationError):
        MenuItemMacros(
            calories=-1.0,
            protein_g=10.0,
            carbs_g=10.0,
            fat_g=10.0,
            confidence=0.5,
        )


def test_menu_item_macros_rejects_invalid_confidence() -> None:
    with pytest.raises(ValidationError):
        MenuItemMacros(
            calories=500.0,
            protein_g=20.0,
            carbs_g=40.0,
            fat_g=10.0,
            confidence=1.1,
        )


def test_normalize_macro_payload() -> None:
    macros = MenuItemMacros(
        calories=500.0,
        protein_g=20.0,
        carbs_g=40.0,
        fat_g=10.0,
        confidence=0.81,
        warnings=["estimated_from_analog"],
        sources=["https://example.com"],
    )

    normalized = normalize_macro_payload(macros)

    assert normalized["calories"] == 500.0
    assert normalized["protein_g"] == 20.0
    assert normalized["carbs_g"] == 40.0
    assert normalized["fat_g"] == 10.0
    assert normalized["confidence"] == 0.81
    assert normalized["warnings"] == ["estimated_from_analog"]
    assert normalized["sources"] == ["https://example.com"]
    assert normalized["serving_basis"] == "per_item"
