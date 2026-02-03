from typing import ClassVar

from starlette_admin import BaseField

from backend.admin.fields import AdminLinkField, MarkdownField
from backend.admin.views.base import BaseModelView
from backend.admin.views.helpers import pretty_json_fields_set, wrap_pretty_json_field
from backend.apps.llmops.models import RunModel


class RunAdminView(BaseModelView):
    label = "Runs"
    name = "Run"
    identity = "run"

    exclude_fields_from_list = (
        "id",
        "input_json",
        "output_json",
        "error_message",
        "job_admin_url",
    )

    list_fields = (
        "job_type",
        "job_id",
        "stage",
        "attempt",
        "model",
        "latency_ms",
        "status",
        "confidence",
        "created_at",
        "updated_at",
    )

    exclude_fields_from_create = (
        "created_at",
        "updated_at",
    )
    exclude_fields_from_edit = (
        "created_at",
        "updated_at",
    )

    searchable_fields = (
        "job_type",
        "stage",
        "model",
        "status",
        "error_message",
    )
    sortable_fields = (
        "id",
        "job_type",
        "job_id",
        "stage",
        "attempt",
        "model",
        "latency_ms",
        "status",
        "confidence",
        "created_at",
        "updated_at",
    )

    pretty_json_fields: ClassVar[set[str]] = pretty_json_fields_set(
        {"input_json", "output_json"}
    )

    link_fields: ClassVar[dict[str, str]] = {
        "job_admin_url": "Open Job",
    }

    def __init__(
        self,
        model: type[RunModel],
        icon: str | None = None,
        name: str | None = None,
        label: str | None = None,
        identity: str | None = None,
    ) -> None:
        super().__init__(
            model=model, icon=icon, name=name, label=label, identity=identity
        )
        self.fields = [self._normalize_field(field) for field in self.fields]
        self.fields.extend(self._build_link_fields())

    @classmethod
    def _build_link_fields(cls) -> list[BaseField]:
        fields: list[BaseField] = []
        for field_name, label in cls.link_fields.items():
            fields.append(
                AdminLinkField(
                    field_name,
                    label=label,
                    exclude_from_list=True,
                    exclude_from_create=True,
                    exclude_from_edit=True,
                    searchable=False,
                    orderable=False,
                    render_function_key="admin_link",
                    display_template="displays/admin_link.html",
                    link_label=label,
                )
            )
        return fields

    @classmethod
    def _normalize_field(cls, field: BaseField) -> BaseField:
        if field.name == "prompt":
            field_data = field.dict()
            field_data.pop("type", None)
            field_data.pop("display_template", None)
            field_data.pop("form_template", None)
            return MarkdownField(**field_data)
        return wrap_pretty_json_field(field, cls.pretty_json_fields)


view = RunAdminView(RunModel, icon="fa fa-play")
