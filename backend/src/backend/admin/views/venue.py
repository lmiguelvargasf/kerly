from collections.abc import Sequence
from typing import Any, ClassVar

from sqlalchemy import update
from starlette.requests import Request
from starlette_admin import BaseField, row_action
from starlette_admin._types import RequestAction
from starlette_admin.contrib.sqla.converters import BaseSQLAModelConverter
from starlette_admin.exceptions import ActionFailed
from starlette_admin.fields import HasMany, StringField

from backend.admin.fields import AdminLinkField
from backend.admin.views.base import BaseModelView
from backend.admin.views.helpers import pretty_json_fields_set, wrap_pretty_json_field
from backend.apps.venues.models import MenuItemMacroStatus, MenuItemModel, VenueModel

VENUE_NOT_FOUND_ERROR = "Venue not found."


class VenueAdminView(BaseModelView):
    label = "Venues"
    name = "Venue"
    identity = "venue"
    detail_template = "venue_detail.html"

    link_fields: ClassVar[dict[str, str]] = {
        "menu_url": "Open Menu",
        "resolved_menu_url": "Open Resolved Menu",
        "image_url": "Open Image",
        "yelp_url": "Open Yelp",
    }
    pretty_json_fields: ClassVar[set[str]] = pretty_json_fields_set({"raw_yelp"})

    list_fields = (
        "name",
        "category",
        "full_address",
        "menu_items_ready_for_macro_sync",
        "review_count",
        "rating",
        "price",
        "phone",
        "menu_url",
        "resolved_menu_url",
        "created_at",
        "updated_at",
        "deleted_at",
    )

    exclude_fields_from_detail = (
        "id",
        "address1",
        "address2",
        "address3",
        "city",
        "zip_code",
        "state",
        "country",
        "business_hours",
    )
    exclude_fields_from_create = (
        "created_at",
        "deleted_at",
        "updated_at",
    )
    exclude_fields_from_edit = (
        "created_at",
        "deleted_at",
        "updated_at",
    )

    searchable_fields = (
        "name",
        "category",
        "rating",
        "review_count",
        "price",
        "city",
        "state",
        "yelp_id",
        "menu_url",
        "resolved_menu_url",
        "menu_items_ready_for_macro_sync",
    )
    sortable_fields = (
        "id",
        "name",
        "menu_items_ready_for_macro_sync",
        "rating",
        "review_count",
        "price",
        "created_at",
        "updated_at",
    )

    @classmethod
    def _link_field(cls, field: BaseField) -> BaseField:
        field_data = field.dict()
        field_data.pop("type", None)
        field_data["render_function_key"] = "admin_link"
        field_data["display_template"] = "displays/admin_link.html"
        field_data["link_label"] = cls.link_fields.get(field.name, "Open Link")
        return AdminLinkField(**field_data)

    @classmethod
    def _normalize_field(cls, field: BaseField) -> BaseField:
        if field.name == "menu_items":
            return HasMany("menu_items", identity="menu-item")
        if field.name == "menu_sync_jobs":
            return HasMany("menu_sync_jobs", identity="menu-sync-job")
        if field.name in cls.link_fields:
            return cls._link_field(field)
        return wrap_pretty_json_field(field, cls.pretty_json_fields)

    def __init__(
        self,
        model: type[Any],
        icon: str | None = None,
        name: str | None = None,
        label: str | None = None,
        identity: str | None = None,
        converter: BaseSQLAModelConverter | None = None,
    ) -> None:
        super().__init__(
            model=model,
            icon=icon,
            name=name,
            label=label,
            identity=identity,
            converter=converter,
        )
        self.fields = [self._normalize_field(field) for field in self.fields]
        self.fields.append(
            StringField(
                "full_address",
                exclude_from_create=True,
                exclude_from_edit=True,
                orderable=False,
                searchable=False,
            )
        )

    def get_fields_list(
        self, request: Request, action: RequestAction = RequestAction.LIST
    ) -> Sequence[BaseField]:
        fields = super().get_fields_list(request, action)
        if action != RequestAction.LIST:
            return fields
        fields_by_name = {field.name: field for field in fields}
        return [
            fields_by_name[name] for name in self.list_fields if name in fields_by_name
        ]

    @row_action(
        name="clear_all_menu_item_macros",
        text="Reset All Item Macros",
        confirmation=(
            "This will clear calories, protein, carbs, and fat for all menu items "
            "in this venue and set macro status to pending."
        ),
        icon_class="fa-solid fa-broom",
        submit_btn_text="Yes, reset all",
        submit_btn_class="btn-danger",
        action_btn_class="btn-outline-danger",
        exclude_from_list=True,
    )
    async def clear_all_menu_item_macros_row_action(
        self,
        request: Request,
        pk: object,
    ) -> str:
        session = request.state.session
        venue = await self.find_by_pk(request, pk)
        if venue is None:
            raise ActionFailed(VENUE_NOT_FOUND_ERROR)

        venue_id = int(str(pk))
        result = await session.execute(
            update(MenuItemModel)
            .where(MenuItemModel.venue_id == venue_id)
            .values(
                calories=None,
                protein_g=None,
                carbs_g=None,
                fat_g=None,
                macro_status=MenuItemMacroStatus.PENDING,
            )
        )
        await session.commit()

        affected_rows = result.rowcount or 0
        if affected_rows == 1:
            return "Reset macros for 1 menu item."
        return f"Reset macros for {affected_rows} menu items."


view = VenueAdminView(VenueModel, icon="fa fa-map-marker")
