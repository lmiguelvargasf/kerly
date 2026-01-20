from starlette_admin.contrib.sqla import ModelView

from backend.apps.venues.models import VenueModel


class VenueAdminView(ModelView):
    label = "Venues"
    name = "Venue"
    identity = "venue"

    exclude_fields_from_list = (
        "attributes",
        "business_hours",
        "categories",
        "display_address",
        "transactions",
    )
    exclude_fields_from_detail = (
        "attributes",
        "business_hours",
        "categories",
        "display_address",
        "transactions",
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

    searchable_fields = ("name", "alias", "city", "state", "yelp_id")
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


view = VenueAdminView(VenueModel, icon="fa fa-map-marker")
