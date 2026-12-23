"""
dj_payments_rest.validators
===========================

Validators for the dj_payments_rest package.
"""

from rest_framework.exceptions import ValidationError

from .configs import settings
from .constants import INVALID_CURRENCY_CODE


def validate_currency_code(currency: str) -> None:
    if currency not in settings.SETTINGS.ALLOWED_CURRENCIES:
        raise ValidationError(
            {
                "detail": f"{INVALID_CURRENCY_CODE}: Currency '{currency}' is not supported."
            }
        )
