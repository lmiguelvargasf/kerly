from starlette_admin.contrib.sqla import ModelView
from starlette_admin.fields import HasMany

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

    def __init__(
        self,
        model: type[PromptModel],
        icon: str | None = None,
        name: str | None = None,
        label: str | None = None,
        identity: str | None = None,
    ) -> None:
        super().__init__(
            model=model, icon=icon, name=name, label=label, identity=identity
        )
        self.fields = [
            HasMany("runs", identity="run") if field.name == "runs" else field
            for field in self.fields
        ]


view = PromptAdminView(PromptModel, icon="fa fa-file-alt")
