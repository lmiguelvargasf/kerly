from typing import ClassVar

from starlette_admin import BaseField
from starlette_admin.fields import HasOne

from backend.admin.fields import AdminLinkField, ExpandableBlobField
from backend.admin.views.base import BaseModelView
from backend.admin.views.helpers import pretty_json_fields_set, wrap_pretty_json_field
from backend.apps.venues.models import MenuIngestionJobModel


class MenuIngestionJobAdminView(BaseModelView):
    label = "Menu Ingestion Jobs"
    name = "Menu Ingestion Job"
    identity = "menu-ingestion-job"

    link_fields: ClassVar[dict[str, str]] = {
        "menu_url": "Open Menu",
        "final_url": "Open Final URL",
    }

    list_fields = (
        "venue",
        "menu_url",
        "status",
        "fetch_attempts",
        "extract_attempts",
        "final_url",
        "http_status",
        "content_type_detected",
        "content_bytes",
        "fetched_at",
        "extract_model",
        "extracted_at",
    )

    exclude_fields_from_list = (
        "content_blob",
        "content_sha256",
        "extracted_payload",
        "persist_summary",
        "last_error",
        "id",
    )

    exclude_fields_from_create = (
        "created_at",
        "updated_at",
        "fetched_at",
        "extracted_at",
        "content_blob",
    )
    exclude_fields_from_edit = (
        "created_at",
        "updated_at",
        "fetched_at",
        "extracted_at",
        "content_blob",
    )

    searchable_fields = (
        "menu_url",
        "status",
        "content_type_detected",
        "last_error",
    )
    sortable_fields = (
        "id",
        "venue_id",
        "status",
        "fetch_attempts",
        "extract_attempts",
        "content_bytes",
        "fetched_at",
    )
    pretty_json_fields: ClassVar[set[str]] = pretty_json_fields_set(
        {"extracted_payload", "persist_summary"}
    )

    def __init__(
        self,
        model: type[MenuIngestionJobModel],
        icon: str | None = None,
        name: str | None = None,
        label: str | None = None,
        identity: str | None = None,
    ) -> None:
        super().__init__(
            model=model, icon=icon, name=name, label=label, identity=identity
        )
        self.fields = [self._normalize_field(field) for field in self.fields]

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
        if field.name == "venue":
            return HasOne("venue", identity="venue")
        if field.name == "content_blob":
            field_data = field.dict()
            field_data.pop("type", None)
            field_data.pop("display_template", None)
            return ExpandableBlobField(**field_data)
        if field.name in cls.link_fields:
            return cls._link_field(field)
        return wrap_pretty_json_field(field, cls.pretty_json_fields)


view = MenuIngestionJobAdminView(MenuIngestionJobModel, icon="fa fa-download")
