from starlette_admin.contrib.sqla import ModelView

from backend.apps.geo.models import SearchRegionModel


class SearchRegionAdminView(ModelView):
    label = "Search Regions"
    name = "Search Region"
    identity = "search-region"

    exclude_fields_from_list = ("id",)

    exclude_fields_from_create = (
        "created_at",
        "updated_at",
    )
    exclude_fields_from_edit = (
        "created_at",
        "updated_at",
    )

    searchable_fields = (
        "name",
        "center_latitude",
        "center_longitude",
        "box_half_width",
        "box_half_height",
        "search_radius",
    )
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


view = SearchRegionAdminView(SearchRegionModel, icon="fa fa-crosshairs")
