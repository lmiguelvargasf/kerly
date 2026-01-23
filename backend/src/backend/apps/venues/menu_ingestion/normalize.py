import re
from decimal import ROUND_HALF_UP, Decimal

_NUMBER_RE = re.compile(r"(\d+(?:\.\d+)?)")


def normalize_name(name: str) -> str:
    """Normalize a menu item name for deduping."""
    return " ".join(name.split()).strip().casefold()


def parse_price(price_str: str | None) -> Decimal | None:
    """Parse the first numeric value in a price string into a Decimal."""
    if not price_str:
        return None
    match = _NUMBER_RE.search(price_str)
    if not match:
        return None
    value = Decimal(match.group(1))
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def to_decimal(value: float | None) -> Decimal | None:
    """Convert a float to Decimal without float artifacts."""
    if value is None:
        return None
    return Decimal(str(value))


def make_dedupe_key(normalized_name: str, price: Decimal | None) -> str:
    """Create a stable dedupe key for a menu item."""
    return f"{normalized_name}|p={price if price is not None else 'null'}"
