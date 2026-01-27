from collections.abc import Sequence

from starlette.requests import Request
from starlette_admin import BaseField
from starlette_admin._types import RequestAction
from starlette_admin.contrib.sqla import ModelView

from backend.apps.geo.models import SearchRegionModel

from .mapbox_detail import MapboxDetailMixin


class SearchRegionAdminView(MapboxDetailMixin, ModelView):
    label = "Search Regions"
    name = "Search Region"
    identity = "search-region"
    detail_template = "detail_with_map.html"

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

    def get_map_view(self, obj: object, request: Request) -> dict[str, object] | None:
        if not isinstance(obj, SearchRegionModel):
            return None
        if obj.center_latitude is None or obj.center_longitude is None:
            return None
        map_view = self.build_map_view(
            latitude=float(obj.center_latitude),
            longitude=float(obj.center_longitude),
        )
        map_view["polygon"] = obj.geojson_polygon
        map_view["points"] = [point.geojson_position for point in obj.search_points]
        map_view["search_radius"] = float(obj.search_radius)
        return map_view


view = SearchRegionAdminView(SearchRegionModel, icon="fa fa-crosshairs")
