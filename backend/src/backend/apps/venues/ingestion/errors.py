class YelpApiError(RuntimeError):
    def __init__(self, status_code: int | None = None) -> None:
        super().__init__(f"Error with status code {status_code}")
        self.status_code = status_code
