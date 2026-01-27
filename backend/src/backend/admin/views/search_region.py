from collections.abc import Sequence

from starlette.requests import Request
from starlette_admin import BaseField
from starlette_admin._types import RequestAction
from starlette_admin.contrib.sqla import ModelView

from backend.admin.fields import MapboxMapField
from backend.apps.geo.models import SearchRegionModel


class SearchRegionAdminView(ModelView):
    label = "Search Regions"
    name = "Search Region"
    identity = "search-region"
    detail_template = "detail_search_region.html"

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

    def __init__(
        self,
        model: type[SearchRegionModel],
        icon: str | None = None,
        name: str | None = None,
        label: str | None = None,
        identity: str | None = None,
    ) -> None:
        super().__init__(
            model=model,
            icon=icon,
            name=name,
            label=label,
            identity=identity,
        )
        self.fields = list(self.fields)
        self.fields.append(
            MapboxMapField(
                "map",
                label="Map",
                exclude_from_list=True,
                exclude_from_create=True,
                exclude_from_edit=True,
                searchable=False,
                orderable=False,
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


view = SearchRegionAdminView(SearchRegionModel, icon="fa fa-crosshairs")
