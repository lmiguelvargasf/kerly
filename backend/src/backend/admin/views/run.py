from collections.abc import Sequence
from typing import ClassVar

from starlette.requests import Request
from starlette_admin import BaseField
from starlette_admin._types import RequestAction
from starlette_admin.fields import URLField

from backend.admin.fields import AdminLabelLinkField, ExpandableMarkdownField
from backend.admin.views.base import BaseModelView
from backend.admin.views.helpers import pretty_json_fields_set, wrap_pretty_json_field
from backend.apps.llmops.models import RunModel


class RunAdminView(BaseModelView):
    label = "Runs"
    name = "Run"
    identity = "run"
    detail_template = "run_detail.html"

    exclude_fields_from_list = (
        "id",
        "prompt",
        "input_json",
        "output_json",
        "error_message",
        "job_admin_url",
    )

    list_fields = (
        "job_admin_link",
        "status",
        "stage",
        "attempt",
        "model",
        "feature",
        "latency_ms",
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
        "feature",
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
        "feature",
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
        "job_admin_link": "Job",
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
        hidden_fields = {"id", "job_type", "job_id"}
        fields = [field for field in fields if field.name not in hidden_fields]
        fields_by_name = {field.name: field for field in fields}
        ordered_names = (
            "job_admin_link",
            "stage",
            "attempt",
            "model",
            "feature",
            "prompt",
            "input_json",
            "output_json",
            "status",
            "latency_ms",
            "confidence",
            "error_message",
            "created_at",
            "updated_at",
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
        field_data.pop("display_template", None)
        field_data.pop("render_function_key", None)
        field_data["link_label"] = "View"
        return AdminLabelLinkField(**field_data)

    @classmethod
    def _build_link_fields(cls) -> list[BaseField]:
        fields: list[BaseField] = []
        for field_name, label in cls.link_fields.items():
            base_field = URLField(
                field_name,
                label=label,
                exclude_from_list=False,
                exclude_from_create=True,
                exclude_from_edit=True,
                searchable=False,
                orderable=False,
            )
            fields.append(cls._link_field(base_field))
        return fields

    @classmethod
    def _normalize_field(cls, field: BaseField) -> BaseField:
        if field.name == "prompt":
            field_data = field.dict()
            field_data.pop("type", None)
            field_data.pop("display_template", None)
            field_data.pop("form_template", None)
            field_data["expandable_label"] = "Prompt"
            return ExpandableMarkdownField(**field_data)
        return wrap_pretty_json_field(field, cls.pretty_json_fields)


view = RunAdminView(RunModel, icon="fa fa-play")
