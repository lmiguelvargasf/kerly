from collections.abc import Sequence
from typing import Any

from starlette.requests import Request
from starlette_admin import BaseField
from starlette_admin._types import RequestAction
from starlette_admin.contrib.sqla import ModelView
from starlette_admin.contrib.sqla.converters import BaseSQLAModelConverter
from starlette_admin.fields import HasMany, StringField, URLField

from backend.apps.venues.models import VenueModel


class MenuURLField(URLField):
    render_function_key = "menu_link"
    display_template = "displays/menu_link.html"

    def additional_js_links(self, request: Request, action: RequestAction) -> list[str]:
        if action != RequestAction.LIST:
            return []
        return [
            str(
                request.url_for(
                    f"{request.app.state.ROUTE_NAME}:statics",
                    path="js/menu_link.js",
                )
            )
        ]


class VenueAdminView(ModelView):
    label = "Venues"
    name = "Venue"
    identity = "venue"

    list_fields = (
        "id",
        "name",
        "category",
        "full_address",
        "review_count",
        "rating",
        "price",
        "phone",
        "menu_url",
        "latitude",
        "longitude",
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
    )
    sortable_fields = (
        "id",
        "name",
        "rating",
        "review_count",
        "price",
        "created_at",
        "updated_at",
    )

    @staticmethod
    def _menu_url_field(field: BaseField) -> BaseField:
        field_data = field.dict()
        field_data.pop("type", None)
        field_data["render_function_key"] = "menu_link"
        field_data["display_template"] = "displays/menu_link.html"
        return MenuURLField(**field_data)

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
        self.fields = [
            HasMany("menu_items", identity="menu-item")
            if field.name == "menu_items"
            else self._menu_url_field(field)
            if field.name == "menu_url"
            else field
            for field in self.fields
        ]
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


view = VenueAdminView(VenueModel, icon="fa fa-map-marker")
