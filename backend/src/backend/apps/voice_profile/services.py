from advanced_alchemy.extensions.litestar import repository, service

from .models import VoiceProfileModel


class VoiceProfileService(service.SQLAlchemyAsyncRepositoryService[VoiceProfileModel]):
    class Repo(repository.SQLAlchemyAsyncRepository[VoiceProfileModel]):
        model_type = VoiceProfileModel

    repository_type = Repo

    async def upsert_for_user(
        self,
        *,
        user_id: int,
        weight: str,
        height: str,
        activity_level: str,
        goal: str,
    ) -> VoiceProfileModel:
        existing = await self.get_one_or_none(user_id=user_id)
        data = {
            "user_id": user_id,
            "weight": weight,
            "height": height,
            "activity_level": activity_level,
            "goal": goal,
        }
        if existing is not None:
            return await self.update(data, item_id=existing.id, auto_commit=True)
        return await self.create(data, auto_commit=True)
