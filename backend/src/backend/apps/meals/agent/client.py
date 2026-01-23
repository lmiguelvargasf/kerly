from enum import StrEnum


class GeminiMacroModel(StrEnum):
    gemini_3_flash_preview = "gemini-3-flash-preview"
    gemini_2_5_flash = "gemini-2.5-flash"


GEMINI_MACRO_MODELS = [model.value for model in GeminiMacroModel]


def is_rate_limit_error(exc: Exception) -> bool:
    status_code = getattr(exc, "status_code", None)
    if status_code == 429:
        return True
    return "RESOURCE_EXHAUSTED" in str(exc) or "429" in str(exc)
