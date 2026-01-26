class ApiError(RuntimeError):
    def __init__(
        self, status_code: int | None = None, message: str = "Yelp API error"
    ) -> None:
        super().__init__(message)
        self.status_code = status_code


class UnknownNeighborhoodError(ValueError):
    def __init__(self, neighborhood: str, *, choices: tuple[str, ...]) -> None:
        choices_list = ", ".join(choices)
        message = (
            f"Unknown neighborhood '{neighborhood}'. Choose one of: {choices_list}."
        )
        super().__init__(message)
