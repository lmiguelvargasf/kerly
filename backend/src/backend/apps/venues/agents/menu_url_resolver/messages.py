INVALID_JSON_MESSAGE = (
    "Your JSON output was invalid. Please try again with the correct format."
)
BLOCKED_DOMAIN_MESSAGE = (
    "The URL {candidate_url} is on the BLOCKED/BANNED list. "
    "You are strictly forbidden from using generic marketplaces like BeyondMenu, "
    "GrubHub, or DoorDash. "
    "1. Discard this URL immediately. "
    "2. Return the next valid candidate from your search results. "
    "3. If no other candidates exist for this step, proceed to the NEXT Protocol "
    "Step."
)
NEXT_STEP_MESSAGE = (
    "You returned null, confirming no valid URL was found for the current step. "
    "IMMEDIATELY execute the NEXT step of the Execution Protocol "
    "(e.g., if you finished Official, start Social Media Search; "
    "if Social finished, start Yelp)."
)
URL_ERROR_STATUS_MESSAGE = (
    "The URL {candidate_url} returned an error status. "
    "Review your previous search results. "
    "If there is another valid candidate for the CURRENT Protocol Step, return it "
    "now. "
    "If you have exhausted all candidates for the current step, IMMEDIATELY "
    "proceed to the next Protocol Step."
)
URL_UNREACHABLE_MESSAGE = (
    "The URL {candidate_url} is unreachable. "
    "Try the next best candidate from your search list. "
    "If none remain, proceed to the next Protocol Step."
)
DEFAULT_THOUGHT_PROCESS = "No thought process available."
