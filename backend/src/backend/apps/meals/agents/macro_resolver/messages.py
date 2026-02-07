INVALID_JSON_MESSAGE = (
    "Your JSON output was invalid or did not match the required schema. "
    "Return ONLY a JSON object that matches MenuItemMacros."
)

NO_TEXT_OUTPUT_MESSAGE = (
    "The previous response did not include text output. "
    "Return ONLY a JSON object that matches MenuItemMacros."
)

RETRY_MESSAGE = (
    "Retry now with your best grounded per-item macro estimate. "
    "Do not return null for calories/protein_g/carbs_g/fat_g; estimate all four "
    "macro fields and keep confidence between 0 and 1. "
    "Keep thought_process under 200 characters and include at most 3 sources."
)

EMPTY_PAYLOAD_WARNING = "no_macro_data_extracted"
EMPTY_PAYLOAD_ERROR = "resolve_error:max_attempts_exhausted"
