from advanced_alchemy.base import metadata_registry

from backend.apps.users.models import UserModel as UserModel
from backend.apps.voice_profile.models import VoiceProfileModel as VoiceProfileModel

metadata = metadata_registry[None]
