from litestar import Controller, post

from .schemas import Height, ParsedProfileResult, UserProfile, Weight


class VoiceProfileController(Controller):
    path = "/api/voice-profile"

    @post(path="/parse")
    async def parse_voice_profile(self, data: UserProfile) -> ParsedProfileResult:
        _ = data
        return ParsedProfileResult(
            weight=Weight(value=70.0, unit="kg"),
            height=Height(value_cm=175.0),
            activity_level="moderate",
            goal="lose",
            confidence=0.88,
            missing_fields=[],
        )
