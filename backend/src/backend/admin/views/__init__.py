from starlette_admin.views import CustomView, DropDown

from .base import BaseModelView
from .macro_enrichment_job import view as macro_enrichment_job_view
from .menu_ingestion_job import view as menu_ingestion_job_view
from .menu_item import view as menu_item_view
from .menu_sync_job import view as menu_sync_job_view
from .prompt import view as prompt_view
from .run import view as run_view
from .search_region import view as search_region_view
from .search_region_map import view as search_region_map_view
from .user import view as user_view
from .venue import view as venue_view

ADMIN_VIEWS: list[BaseModelView | CustomView | DropDown] = [
    user_view,
    DropDown(
        "Coverage",
        icon="fa fa-map",
        views=[
            search_region_map_view,
            search_region_view,
        ],
    ),
    DropDown(
        "Directory",
        icon="fa fa-map-marker",
        views=[
            venue_view,
            menu_item_view,
        ],
    ),
    DropDown(
        "Jobs",
        icon="fa fa-cogs",
        views=[
            menu_ingestion_job_view,
            menu_sync_job_view,
            macro_enrichment_job_view,
        ],
    ),
    DropDown(
        "LLMOps",
        icon="fa fa-robot",
        views=[
            prompt_view,
            run_view,
        ],
    ),
]
