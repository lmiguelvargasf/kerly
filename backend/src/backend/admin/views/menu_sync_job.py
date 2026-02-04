from collections.abc import Sequence
from typing import Any, ClassVar

from starlette.requests import Request
from starlette_admin import BaseField
from starlette_admin._types import RequestAction
from starlette_admin.exceptions import FormValidationError
from starlette_admin.fields import HasMany, HasOne

from backend.admin.fields import AdminLinkField
from backend.admin.views.base import BaseModelView
from backend.admin.views.helpers import pretty_json_fields_set, wrap_pretty_json_field
from backend.apps.venues.models import MenuSyncJobModel


class MenuSyncJobAdminView(BaseModelView):
    label = "Menu Sync Jobs"
    name = "Menu Sync Job"
    identity = "menu-sync-job"
    create_template = "menu_sync_job_create.html"
    detail_template = "menu_sync_job_detail.html"

    link_fields: ClassVar[dict[str, str]] = {
        "final_url": "Open Final URL",
    }

    list_fields = (
        "status",
        "final_url",
        "venue",
        "url_resolution_method",
        "url_validation_attempts",
        "extraction_attempts",
        "created_at",
    )

    exclude_fields_from_list = (
        "extracted_payload",
        "summary",
        "error_message",
        "id",
    )

    exclude_fields_from_create = (
        "created_at",
        "updated_at",
        "url_validated_at",
        "extracted_at",
        "synced_at",
    )
    exclude_fields_from_edit = (
        "created_at",
        "updated_at",
        "url_validated_at",
        "extracted_at",
        "synced_at",
    )

    searchable_fields = (
        "status",
        "final_url",
        "failed_stage",
        "error_message",
    )
    sortable_fields = (
        "id",
        "venue_id",
        "status",
        "url_validation_attempts",
        "extraction_attempts",
        "created_at",
        "updated_at",
        "synced_at",
    )

    pretty_json_fields: ClassVar[set[str]] = pretty_json_fields_set(
        {"extracted_payload", "summary"}
    )

    def __init__(
        self,
        model: type[MenuSyncJobModel],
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
            "venue",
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
    def _link_field(cls, field: BaseField) -> BaseField:
        field_data = field.dict()
        field_data.pop("type", None)
        field_data["render_function_key"] = "admin_link"
        field_data["display_template"] = "displays/admin_link.html"
        field_data["link_label"] = cls.link_fields.get(field.name, "Open Link")
        return AdminLinkField(**field_data)

    @classmethod
    def _normalize_field(cls, field: BaseField) -> BaseField:
        if field.name == "runs":
            return HasMany("runs", identity="run")
        if field.name == "venue":
            return HasOne("venue", identity="venue")
        if field.name in cls.link_fields:
            return cls._link_field(field)
        return wrap_pretty_json_field(field, cls.pretty_json_fields)

    async def validate(self, request: Request, data: dict[str, Any]) -> None:
        venue = data.get("venue")
        if venue in (None, ""):
            raise FormValidationError({"venue": "Venue is required."})
        for field in ("final_url", "error_message"):
            if data.get(field) == "":
                data[field] = None
        if data.get("final_url") and not data.get("url_resolution_method"):
            raise FormValidationError(
                {"url_resolution_method": "Required when final_url is set."}
            )
        await super().validate(request, data)


view = MenuSyncJobAdminView(MenuSyncJobModel, icon="fa fa-refresh")
