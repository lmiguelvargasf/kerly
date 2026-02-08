class MacroSyncJobNotFoundError(LookupError):
    def __init__(self, job_id: int) -> None:
        self.job_id = job_id
        super().__init__(f"Macro sync job {job_id} not found.")


class MenuItemNotFoundError(LookupError):
    def __init__(self, menu_item_id: int) -> None:
        self.menu_item_id = menu_item_id
        super().__init__(f"Menu item {menu_item_id} not found.")


class MealRecommendationNotFoundError(LookupError):
    def __init__(self, detail: str = "no_recommendation_candidates") -> None:
        self.detail = detail
        super().__init__(detail)


class MealRecommendationGenerationError(RuntimeError):
    def __init__(self, detail: str = "recommendation_generation_failed") -> None:
        self.detail = detail
        super().__init__(detail)
