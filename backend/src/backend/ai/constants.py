from enum import StrEnum


class GeminiModel(StrEnum):
    gemini_3_pro_preview = "gemini-3-pro-preview"
    gemini_3_flash_preview = "gemini-3-flash-preview"
    gemini_2_5_flash = "gemini-2.5-flash"


GEMINI_MODELS = [model.value for model in GeminiModel]
