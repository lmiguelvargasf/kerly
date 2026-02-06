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
    "Use null for unknown numeric fields and keep confidence between 0 and 1."
)

EMPTY_PAYLOAD_WARNING = "no_macro_data_extracted"
EMPTY_PAYLOAD_ERROR = "resolve_error:max_attempts_exhausted"
