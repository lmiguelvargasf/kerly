class MacroSyncJobNotFoundError(LookupError):
    def __init__(self, job_id: int) -> None:
        self.job_id = job_id
        super().__init__(f"Macro sync job {job_id} not found.")


class MenuItemNotFoundError(LookupError):
    def __init__(self, menu_item_id: int) -> None:
        self.menu_item_id = menu_item_id
        super().__init__(f"Menu item {menu_item_id} not found.")
