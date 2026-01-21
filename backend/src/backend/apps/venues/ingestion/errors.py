class ApiError(RuntimeError):
    def __init__(
        self, status_code: int | None = None, message: str = "Yelp API error"
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
