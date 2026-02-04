class VenueNotFoundError(LookupError):
    def __init__(self, venue_id: int) -> None:
        self.venue_id = venue_id
        super().__init__(f"Venue {venue_id} not found.")


class MenuSyncJobNotFoundError(LookupError):
    def __init__(self, job_id: int) -> None:
        self.job_id = job_id
        super().__init__(f"Menu sync job {job_id} not found.")
