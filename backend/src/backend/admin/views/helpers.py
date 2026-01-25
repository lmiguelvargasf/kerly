from __future__ import annotations

from collections.abc import Iterable

from starlette_admin import BaseField

from backend.admin.fields import PrettyJSONField


def wrap_pretty_json_field(field: BaseField, pretty_fields: Iterable[str]) -> BaseField:
    """Return a `PrettyJSONField` when the field matches a pretty name."""
    if field.name not in set(pretty_fields):
        return field

    field_data = field.dict()
    field_data.pop("type", None)
    field_data.pop("display_template", None)
    return PrettyJSONField(**field_data)


def pretty_json_fields_set(names: Iterable[str]) -> set[str]:
    """Return a set for faster membership checks."""
    return set(names)
