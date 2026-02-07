from collections.abc import Sequence
from typing import Any, ClassVar

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.requests import Request
from starlette_admin import BaseField, row_action
from starlette_admin._types import RequestAction
from starlette_admin.contrib.sqla.converters import BaseSQLAModelConverter
from starlette_admin.exceptions import ActionFailed
from starlette_admin.fields import HasMany, StringField

from backend.admin.fields import AdminLinkField
from backend.admin.views.base import BaseModelView
from backend.admin.views.helpers import pretty_json_fields_set, wrap_pretty_json_field
from backend.apps.meals.models import MacroSyncJobModel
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

    @staticmethod
    def _menu_item_id_from_value(value: object) -> int | None:
        if isinstance(value, int):
            return value
        if isinstance(value, str) and value.isdigit():
            return int(value)
        return None

    async def _latest_macro_confidence_by_menu_item(
        self,
        *,
        session: AsyncSession,
        menu_item_ids: list[int],
    ) -> dict[int, float]:
        if not menu_item_ids:
            return {}

        latest_confidence_subquery = (
            select(
                MacroSyncJobModel.menu_item_id.label("menu_item_id"),
                MacroSyncJobModel.confidence.label("confidence"),
                func.row_number()
                .over(
                    partition_by=MacroSyncJobModel.menu_item_id,
                    order_by=(
                        MacroSyncJobModel.created_at.desc(),
                        MacroSyncJobModel.id.desc(),
                    ),
                )
                .label("row_number"),
            )
            .where(MacroSyncJobModel.menu_item_id.in_(menu_item_ids))
            .subquery()
        )

        result = await session.execute(
            select(
                latest_confidence_subquery.c.menu_item_id,
                latest_confidence_subquery.c.confidence,
            ).where(latest_confidence_subquery.c.row_number == 1)
        )
        return {
            int(menu_item_id): float(confidence)
            for menu_item_id, confidence in result.all()
            if confidence is not None
        }

    async def serialize(
        self,
        obj: object,
        request: Request,
        action: RequestAction,
        include_relationships: bool = True,
        include_select2: bool = False,
    ) -> dict[str, Any]:
        obj_serialized = await super().serialize(
            obj,
            request,
            action,
            include_relationships=include_relationships,
            include_select2=include_select2,
        )
        if action != RequestAction.DETAIL:
            return obj_serialized

        raw_menu_items = obj_serialized.get("menu_items")
        if not isinstance(raw_menu_items, list):
            return obj_serialized

        menu_items = [item for item in raw_menu_items if isinstance(item, dict)]
        if not menu_items:
            return obj_serialized

        menu_item_ids = [
            menu_item_id
            for menu_item_id in (
                self._menu_item_id_from_value(item.get("id")) for item in menu_items
            )
            if menu_item_id is not None
        ]
        if not menu_item_ids:
            return obj_serialized

        confidence_by_menu_item = await self._latest_macro_confidence_by_menu_item(
            session=request.state.session,
            menu_item_ids=menu_item_ids,
        )
        for item in menu_items:
            menu_item_id = self._menu_item_id_from_value(item.get("id"))
            if menu_item_id is None:
                continue
            confidence = confidence_by_menu_item.get(menu_item_id)
            if confidence is not None:
                item["macro_confidence"] = round(confidence, 2)

        obj_serialized["menu_items"] = menu_items
        return obj_serialized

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
