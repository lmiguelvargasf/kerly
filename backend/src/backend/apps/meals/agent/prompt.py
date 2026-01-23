import json


def build_prompt(
    *,
    venue_snapshot: dict[str, object | None],
    item_snapshot: dict[str, object | None],
) -> str:
    return (
        "Estimate nutrition macros for the menu item using only grounded facts. "
        "Return strict JSON that matches the schema. "
        "If you cannot justify a number, return null for that field. "
        "Provide sources as a list of strings. "
        "Include warnings and errors as lists of strings. "
        "Set serving_basis to 'per_item'.\n\n"
        f"Venue: {json.dumps(venue_snapshot, ensure_ascii=False)}\n"
        f"Item: {json.dumps(item_snapshot, ensure_ascii=False)}"
    )
