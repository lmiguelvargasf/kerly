from collections.abc import Sequence
from typing import Any, ClassVar

from starlette.requests import Request
from starlette_admin import BaseField
from starlette_admin._types import RequestAction
from starlette_admin.exceptions import FormValidationError
from starlette_admin.fields import HasMany, HasOne

from backend.admin.views.base import BaseModelView
from backend.admin.views.helpers import pretty_json_fields_set, wrap_pretty_json_field
from backend.apps.meals.models import MacroSyncJobModel


class MacroSyncJobAdminView(BaseModelView):
    label = "Macro Sync Jobs"
    name = "Macro Sync Job"
    identity = "macro-sync-job"

    list_fields = (
        "status",
        "confidence",
        "menu_item",
        "synced_attempts",
        "synced_at",
        "created_at",
    )

    exclude_fields_from_list = (
        "id",
        "payload",
        "error_message",
        "last_error",
    )

    exclude_fields_from_create = (
        "confidence",
        "created_at",
        "updated_at",
        "synced_at",
    )
    exclude_fields_from_edit = (
        "confidence",
        "created_at",
        "updated_at",
        "synced_at",
    )

    searchable_fields = (
        "status",
        "confidence",
        "error_message",
        "last_error",
    )
    sortable_fields = (
        "id",
        "menu_item_id",
        "status",
        "confidence",
        "synced_attempts",
        "synced_at",
        "created_at",
        "updated_at",
    )

    pretty_json_fields: ClassVar[set[str]] = pretty_json_fields_set({"payload"})

    def __init__(
        self,
        model: type[MacroSyncJobModel],
        icon: str | None = None,
        name: str | None = None,
        label: str | None = None,
        identity: str | None = None,
    ) -> None:
        super().__init__(
            model=model, icon=icon, name=name, label=label, identity=identity
        )
        self.fields = [self._normalize_field(field) for field in self.fields]

    def get_fields_list(
        self, request: Request, action: RequestAction = RequestAction.LIST
    ) -> Sequence[BaseField]:
        fields = super().get_fields_list(request, action)
        if action == RequestAction.LIST:
            fields_by_name = {field.name: field for field in fields}
            return [
                fields_by_name[name]
                for name in self.list_fields
                if name in fields_by_name
            ]
        if action != RequestAction.DETAIL:
            return fields
        fields = [field for field in fields if field.name != "id"]
        fields_by_name = {field.name: field for field in fields}
        ordered_names = (
            "menu_item",
            "runs",
            "status",
        )
        ordered = [
            fields_by_name[name] for name in ordered_names if name in fields_by_name
        ]
        ordered_set = set(ordered_names)
        ordered.extend(field for field in fields if field.name not in ordered_set)
        return ordered

    @classmethod
    def _normalize_field(cls, field: BaseField) -> BaseField:
        if field.name == "runs":
            return HasMany("runs", identity="run")
        if field.name == "menu_item":
            return HasOne("menu_item", identity="menu-item")
        if field.name == "confidence":
            field.read_only = True
            field.exclude_from_create = True
            field.exclude_from_edit = True
            field.search_builder_type = "num"
            return field
        return wrap_pretty_json_field(field, cls.pretty_json_fields)

    async def validate(self, request: Request, data: dict[str, Any]) -> None:
        menu_item = data.get("menu_item")
        if menu_item in (None, ""):
            raise FormValidationError({"menu_item": "Menu item is required."})
        for field in ("error_message", "last_error"):
            if data.get(field) == "":
                data[field] = None
        await super().validate(request, data)


view = MacroSyncJobAdminView(MacroSyncJobModel, icon="fa fa-bolt")
