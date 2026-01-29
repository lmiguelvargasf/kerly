from enum import StrEnum


class GeminiModel(StrEnum):
    GEMINI_3_PRO_PREVIEW = "gemini-3-pro-preview"
    GEMINI_3_FLASH_PREVIEW = "gemini-3-flash-preview"
    GEMINI_2_5_FLASH = "gemini-2.5-flash"


GEMINI_MODELS = [model.value for model in GeminiModel]
