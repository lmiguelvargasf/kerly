class VenueNotFoundError(LookupError):
    def __init__(self, venue_id: int) -> None:
        self.venue_id = venue_id
        super().__init__(f"Venue {venue_id} not found.")
