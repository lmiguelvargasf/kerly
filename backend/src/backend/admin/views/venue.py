from collections.abc import Sequence

from starlette.requests import Request
from starlette_admin import BaseField
from starlette_admin._types import RequestAction
from starlette_admin.contrib.sqla import ModelView

from backend.apps.venues.models import VenueModel


class VenueAdminView(ModelView):
    label = "Venues"
    name = "Venue"
    identity = "venue"

    list_fields = (
        "id",
        "name",
        "category",
        "review_count",
        "rating",
        "price",
        "phone",
        "latitude",
        "longitude",
        "created_at",
        "updated_at",
        "deleted_at",
    )

    exclude_fields_from_list = ("business_hours",)
    exclude_fields_from_detail = ("business_hours",)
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

    searchable_fields = ("name", "city", "state", "yelp_id", "menu_url")
    sortable_fields = (
        "id",
        "name",
        "city",
        "state",
        "rating",
        "review_count",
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


view = VenueAdminView(VenueModel, icon="fa fa-map-marker")
