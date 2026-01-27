from advanced_alchemy.base import metadata_registry

from backend.apps.geo.models import SearchRegionModel as SearchRegionModel
from backend.apps.llmops.models import PromptModel as PromptModel
from backend.apps.llmops.models import RunModel as RunModel
from backend.apps.meals.models import MacroEnrichmentJobModel as MacroEnrichmentJobModel
from backend.apps.users.models import UserModel as UserModel
from backend.apps.venues.models import MenuIngestionJobModel as MenuIngestionJobModel
from backend.apps.venues.models import MenuItemModel as MenuItemModel
from backend.apps.venues.models import VenueModel as VenueModel

metadata = metadata_registry[None]
