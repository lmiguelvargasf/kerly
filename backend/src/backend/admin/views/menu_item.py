from starlette_admin.contrib.sqla import ModelView
from starlette_admin.fields import HasOne

from backend.apps.venues.models import MenuItemModel


class MenuItemAdminView(ModelView):
    label = "Menu Items"
    name = "Menu Item"
    identity = "menu-item"

    exclude_fields_from_create = (
        "created_at",
        "updated_at",
        "deleted_at",
    )
    exclude_fields_from_edit = (
        "created_at",
        "updated_at",
        "deleted_at",
    )

    searchable_fields = (
        "name",
        "description",
    )
    sortable_fields = (
        "id",
        "venue_id",
        "position",
        "name",
        "price",
        "calories",
        "created_at",
        "updated_at",
    )

    def __init__(
        self,
        model: type[MenuItemModel],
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


view = MenuItemAdminView(MenuItemModel, icon="fa fa-utensils")
