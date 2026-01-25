from typing import ClassVar

from starlette_admin import BaseField
from starlette_admin.contrib.sqla import ModelView

from backend.admin.fields import PrettyJSONField
from backend.apps.meals.models import MacroEnrichmentJobModel


class MacroEnrichmentJobAdminView(ModelView):
    label = "Macro Enrichment Jobs"
    name = "Macro Enrichment Job"
    identity = "macro-enrichment-job"

    list_fields = (
        "id",
        "target_type",
        "target_id",
        "status",
        "resolve_attempts",
        "apply_attempts",
        "resolve_model",
        "apply_threshold",
        "resolved_at",
        "applied_at",
        "last_error",
        "created_at",
        "updated_at",
    )

    exclude_fields_from_create = (
        "created_at",
        "updated_at",
        "resolved_at",
        "applied_at",
    )
    exclude_fields_from_edit = (
        "created_at",
        "updated_at",
        "resolved_at",
        "applied_at",
    )

    searchable_fields = (
        "target_type",
        "status",
        "resolve_model",
        "last_error",
    )
    sortable_fields = (
        "id",
        "target_type",
        "target_id",
        "status",
        "resolve_attempts",
        "apply_attempts",
        "created_at",
        "updated_at",
    )

    pretty_json_fields: ClassVar[set[str]] = {
        "resolved_payload",
    }

    def __init__(
        self,
        model: type[MacroEnrichmentJobModel],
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
    def _normalize_field(cls, field: BaseField) -> BaseField:
        if field.name in cls.pretty_json_fields:
            field_data = field.dict()
            field_data.pop("type", None)
            field_data.pop("display_template", None)
            return PrettyJSONField(**field_data)
        return field


view = MacroEnrichmentJobAdminView(MacroEnrichmentJobModel, icon="fa fa-flask")
