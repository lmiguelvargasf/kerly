from dataclasses import dataclass
from functools import cached_property

from google import genai


@dataclass(frozen=True, slots=True)
class GeminiService:
    api_key: str | None

    @property
    def is_configured(self) -> bool:
        return bool(self.api_key)

    @cached_property
    def client(self) -> genai.Client | None:
        if not self.api_key:
            return None
        return genai.Client(api_key=self.api_key)

    def close(self) -> None:
        client = self.client
        if client is not None:
            client.close()
