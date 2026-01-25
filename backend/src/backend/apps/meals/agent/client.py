from backend.ai import GeminiModel

GEMINI_MACRO_MODELS = [model.value for model in GeminiModel]


def is_rate_limit_error(exc: Exception) -> bool:
    status_code = getattr(exc, "status_code", None)
    if status_code == 429:
        return True
    return "RESOURCE_EXHAUSTED" in str(exc) or "429" in str(exc)
