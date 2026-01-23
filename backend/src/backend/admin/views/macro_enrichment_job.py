from starlette_admin.contrib.sqla import ModelView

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


view = MacroEnrichmentJobAdminView(MacroEnrichmentJobModel, icon="fa fa-flask")
