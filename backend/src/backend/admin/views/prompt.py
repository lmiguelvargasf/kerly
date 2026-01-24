from starlette_admin.contrib.sqla import ModelView

from backend.apps.llmops.models import PromptModel


class PromptAdminView(ModelView):
    label = "Prompts"
    name = "Prompt"
    identity = "prompt"

    list_fields = (
        "id",
        "agent_name",
        "version",
        "content",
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
        "agent_name",
        "content",
    )
    sortable_fields = (
        "id",
        "agent_name",
        "version",
        "created_at",
        "updated_at",
    )


view = PromptAdminView(PromptModel, icon="fa fa-file-alt")
