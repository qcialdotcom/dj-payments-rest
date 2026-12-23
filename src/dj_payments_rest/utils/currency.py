"""
dj_payments_rest.utils.currency
===============================

Currency helpers for dj_payments_rest.
"""

from decimal import Decimal

from ..configs import settings


def format_minor_to_major(amount: int, currency: str) -> str:
    """Format a minor-unit amount as a major-unit string, e.g. 10050 INR -> ₹100.50."""
    for item in settings.SETTINGS.ALLOWED_CURRENCIES:
        if item["code"] == currency:
            value = Decimal(amount) / item["subunit_per_unit"]
            number = f"{value:.{item['decimal_places']}f}"

            if item["symbol_on_left"]:
                return f"{item['symbol']}{number}"
            return f"{number} {item['symbol']}"

    return f"{amount} in minor units of {currency}"
