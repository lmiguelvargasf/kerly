class YelpApiError(RuntimeError):
    def __init__(self, status_code: int | None = None) -> None:
        super().__init__()
        self.status_code = status_code
