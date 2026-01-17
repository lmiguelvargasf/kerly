from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class GeminiService:
    api_key: str | None

    @property
    def is_configured(self) -> bool:
        return bool(self.api_key)
