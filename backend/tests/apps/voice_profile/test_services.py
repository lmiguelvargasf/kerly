from backend.apps.users.services import UserService
from backend.apps.voice_profile.services import VoiceProfileService


async def _create_user(service: UserService):
    return await service.create(
        {
            "email": "voice@example.com",
            "password_hash": "hash",
            "first_name": "Voice",
            "last_name": "Tester",
            "is_admin": False,
            "is_active": True,
        },
        auto_commit=True,
    )


async def test_voice_profile_upsert_creates(db_session) -> None:
    user_service = UserService(db_session)
    user = await _create_user(user_service)
    service = VoiceProfileService(db_session)

    profile = await service.upsert_for_user(
        user_id=user.id,
        weight="180",
        height="70",
        activity_level="Moderate",
        goal="Build endurance",
    )

    assert profile.user_id == user.id
    assert profile.weight == "180"
    assert profile.height == "70"
    assert profile.activity_level == "Moderate"
    assert profile.goal == "Build endurance"


async def test_voice_profile_upsert_updates(db_session) -> None:
    user_service = UserService(db_session)
    user = await _create_user(user_service)
    service = VoiceProfileService(db_session)

    profile = await service.upsert_for_user(
        user_id=user.id,
        weight="180",
        height="70",
        activity_level="Moderate",
        goal="Build endurance",
    )

    updated = await service.upsert_for_user(
        user_id=user.id,
        weight="175",
        height="70",
        activity_level="High",
        goal="Maintain",
    )

    assert updated.id == profile.id
    assert updated.weight == "175"
    assert updated.activity_level == "High"
    assert updated.goal == "Maintain"
