from .macro_enrichment_job import view as macro_enrichment_job_view
from .menu_ingestion_job import view as menu_ingestion_job_view
from .menu_item import view as menu_item_view
from .user import view as user_view
from .venue import view as venue_view

ADMIN_VIEWS = [
    user_view,
    venue_view,
    menu_item_view,
    menu_ingestion_job_view,
    macro_enrichment_job_view,
]
