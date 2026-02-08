INVALID_JSON_MESSAGE = (
    "Your JSON output was invalid or did not match the required schema. "
    "Return ONLY a JSON object that matches MealRecommendationOutput."
)

NO_TEXT_OUTPUT_MESSAGE = (
    "The previous response did not include text output. "
    "Return ONLY a JSON object that matches MealRecommendationOutput."
)

INVALID_ID_SELECTION_MESSAGE = (
    "You selected menu_item_id values that are not in the candidate set. "
    "Retry and choose only IDs from the provided candidates."
)

PREFERRED_ID_MISMATCH_MESSAGE = (
    "The recommended_menu_item_id must match preferred_recommended_menu_item_id "
    "from the input. Retry using that exact ID."
)

SEAFOOD_ONLY_MISMATCH_MESSAGE = (
    "The user_context requires seafood-only recommendations. Retry and choose a "
    "seafood menu_item_id (fish/shellfish), not chicken/beef/pork/turkey/lamb."
)

RETRY_MESSAGE = (
    "Retry now and return one recommended_menu_item_id, up to 3 "
    "alternative_menu_item_ids, a concise explanation, and warnings when needed."
)

RECOMMENDATION_ERROR = "recommendation_generation_failed"
