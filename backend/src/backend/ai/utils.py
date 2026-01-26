def is_rate_limit_error(exc: Exception) -> bool:
    """Check if an exception is a rate limit error (429)."""
    status_code = getattr(exc, "status_code", None)
    if status_code == 429:
        return True
    return "RESOURCE_EXHAUSTED" in str(exc) or "429" in str(exc)
