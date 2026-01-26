class YelpApiError(RuntimeError):
    def __init__(self, status_code: int, error_text: str) -> None:
        self.status_code = status_code
        self.error_text = error_text
        message = f"Error (status={status_code})"
        message = f"{message}: {error_text}"
        super().__init__(message)
