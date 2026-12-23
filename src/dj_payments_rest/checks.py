"""
dj_payments_rest.checks
=======================

Django system checks for dj_payments_rest.
"""

import re
from typing import Any

from django.core.checks import CheckMessage, Error, register

from .configs import settings


@register("dj_payments_rest")
def check_allowed_currencies(app_configs: Any, **kwargs: Any) -> list[CheckMessage]:
    currencies = settings.SETTINGS.ALLOWED_CURRENCIES

    invalid = [
        currency
        for currency in currencies
        if not isinstance(currency, str) or not re.fullmatch(r"[A-Z]{3}", currency)
    ]

    if invalid:
        return [
            Error(
                f"Invalid currency codes: {', '.join(map(str, invalid))}.",
                hint="ALLOWED_CURRENCIES must contain valid 3-letter uppercase ISO 4217 currency codes.",
                id="dj_payments_rest.E001",
            )
        ]

    return []
