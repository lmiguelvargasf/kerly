from typing import Any

from starlette.requests import Request
from starlette_admin import BaseField
from starlette_admin.exceptions import FormValidationError
from starlette_admin.fields import HasMany, IntegerField

from backend.admin.fields import MarkdownField
from backend.admin.views.base import BaseModelView
from backend.apps.llmops.models import PromptModel


class PromptAdminView(BaseModelView):
    label = "Prompts"
    name = "Prompt"
    identity = "prompt"

    exclude_fields_from_list = (
        "id",
        "content",
        "runs",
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

    @classmethod
    def _normalize_field(cls, field: BaseField) -> BaseField:
        field_data = field.dict()
        field_data.pop("type", None)
        if field.name == "runs":
            field_data["identity"] = "run"
            return HasMany(**field_data)
        if field.name == "content":
            field_data["display_template"] = "displays/markdown.html"
            field_data["form_template"] = "forms/markdown_editor.html"
            return MarkdownField(**field_data)
        if field.name == "version":
            field_data["min"] = 1
            field_data["required"] = True
            field_data.setdefault("help_text", "Must be a positive integer.")
            return IntegerField(**field_data)
        return field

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
        self.fields = [self._normalize_field(field) for field in self.fields]

    async def validate(self, request: Request, data: dict[str, Any]) -> None:
        await super().validate(request, data)
        version = data.get("version")
        if version is None or version <= 0:
            raise FormValidationError({"version": "Version must be greater than 0."})


view = PromptAdminView(PromptModel, icon="fa fa-file-alt")
