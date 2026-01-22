from starlette_admin.contrib.sqla import ModelView
from starlette_admin.fields import HasOne

from backend.apps.venues.models import MenuIngestionJobModel


class MenuIngestionJobAdminView(ModelView):
    label = "Menu Ingestion Jobs"
    name = "Menu Ingestion Job"
    identity = "menu-ingestion-job"

    list_fields = (
        "id",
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
        "last_error",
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
        self.fields = [
            HasOne("venue", identity="venue") if field.name == "venue" else field
            for field in self.fields
        ]


view = MenuIngestionJobAdminView(MenuIngestionJobModel, icon="fa fa-download")
