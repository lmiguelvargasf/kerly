from collections.abc import Sequence

from starlette.requests import Request
from starlette_admin import BaseField
from starlette_admin._types import RequestAction
from starlette_admin.contrib.sqla import ModelView

from backend.apps.geo.models import SearchRegionModel


class SearchRegionAdminView(ModelView):
    label = "Search Regions"
    name = "Search Region"
    identity = "search-region"

    exclude_fields_from_detail = ("id",)

    list_fields = (
        "id",
        "name",
        "center_latitude",
        "center_longitude",
        "box_half_width",
        "box_half_height",
        "search_radius",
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

    searchable_fields = ("name",)
    sortable_fields = (
        "name",
        "center_latitude",
        "center_longitude",
        "box_half_width",
        "box_half_height",
        "search_radius",
        "created_at",
        "updated_at",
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


view = SearchRegionAdminView(SearchRegionModel, icon="fa fa-crosshairs")
