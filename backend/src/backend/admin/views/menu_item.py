from starlette_admin.contrib.sqla import ModelView

from backend.apps.venues.models import MenuItemModel


class MenuItemAdminView(ModelView):
    label = "Menu Items"
    name = "Menu Item"
    identity = "menu_item"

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


view = MenuItemAdminView(MenuItemModel, icon="fa fa-utensils")
