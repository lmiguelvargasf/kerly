from typing import Any

from sqlalchemy import update
from starlette.requests import Request
from starlette_admin import row_action
from starlette_admin.exceptions import ActionFailed, FormValidationError
from starlette_admin.fields import HasOne

from backend.admin.views.base import BaseModelView
from backend.apps.venues.models import MenuItemMacroStatus, MenuItemModel

MENU_ITEM_NOT_FOUND_ERROR = "Menu item not found."


class MenuItemAdminView(BaseModelView):
    label = "Menu Items"
    name = "Menu Item"
    identity = "menu-item"

    exclude_fields_from_list = ("categories",)

    exclude_fields_from_create = (
        "created_at",
        "updated_at",
        "position",
    )
    exclude_fields_from_edit = (
        "created_at",
        "updated_at",
        "position",
    )

    searchable_fields = (
        "name",
        "description",
        "macro_status",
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

    async def validate(self, request: Request, data: dict[str, Any]) -> None:
        venue = data.get("venue")
        if venue in (None, ""):
            raise FormValidationError({"venue": "Venue is required."})
        await super().validate(request, data)

    @row_action(
        name="clear_macros",
        text="Clear Macros",
        confirmation=(
            "This will clear calories, protein, carbs, and fat for this menu item "
            "and set macro status to pending."
        ),
        icon_class="fa-solid fa-rotate-left",
        submit_btn_text="Yes, clear macros",
        submit_btn_class="btn-danger",
        action_btn_class="btn-outline-danger",
        exclude_from_list=True,
    )
    async def clear_macros_row_action(self, request: Request, pk: object) -> str:
        session = request.state.session
        menu_item_id = int(str(pk))
        result = await session.execute(
            update(MenuItemModel)
            .where(MenuItemModel.id == menu_item_id)
            .values(
                calories=None,
                protein_g=None,
                carbs_g=None,
                fat_g=None,
                macro_status=MenuItemMacroStatus.PENDING,
            )
        )
        if (result.rowcount or 0) < 1:
            raise ActionFailed(MENU_ITEM_NOT_FOUND_ERROR)

        await session.commit()
        return "Macros cleared and macro status set to pending."


view = MenuItemAdminView(MenuItemModel, icon="fa fa-utensils")
