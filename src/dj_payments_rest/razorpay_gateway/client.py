"""
dj_payments_rest.razorpay_gateway.client
========================================

Razorpay API client configuration.
"""

import logging

import razorpay
from django.core.exceptions import ImproperlyConfigured, ValidationError

from ..configs import settings
from ..constants import INVALID_CURRENCY_CODE
from ..exceptions import InvalidPaymentDataError
from ..validators import validate_currency_code

logger = logging.getLogger(__name__)


def get_razorpay_client() -> razorpay.Client:
    razorpay_settings = settings.RAZORPAY

    missing = [
        name
        for name in ("RAZORPAY_KEY_ID", "RAZORPAY_KEY_SECRET")
        if not getattr(razorpay_settings, name, None)
    ]

    if missing:
        message = f"Razorpay configuration is missing: {', '.join(missing)}."
        logger.error(message)
        raise ImproperlyConfigured(message)

    return razorpay.Client(
        auth=(
            razorpay_settings.RAZORPAY_KEY_ID,
            razorpay_settings.RAZORPAY_KEY_SECRET,
        )
    )


def check_currency_and_get_minimum_amount_allowed_in_minor_unit(
    currency_code: str,
) -> int:
    """
    Check if the provided currency code is supported and return the minimum allowed amount in minor units.

    Args:
        currency_code (str): The 3-letter ISO 4217 currency code (e.g., "INR", "USD").

    Returns:
        int: The minimum allowed amount in minor units for the specified currency.

    Raises:
        InvalidPaymentDataError: If the currency code is not supported.
        ImproperlyConfigured: If a currency config is missing a required key.
    """
    try:
        validate_currency_code(currency_code)
    except ValidationError as e:
        logger.exception("Currency check: invalid currency code %r", currency_code)
        raise InvalidPaymentDataError(
            f"Currency '{currency_code}' is not supported.",
            code=INVALID_CURRENCY_CODE,
        ) from e

    try:
        for currency in settings.SETTINGS.ALLOWED_CURRENCIES:
            if currency["code"] == currency_code.upper():
                return currency["gateway_minimum_allowed_amount_in_minor_unit"]
    except KeyError as e:
        logger.exception("Currency check: missing key in ALLOWED_CURRENCIES")
        raise ImproperlyConfigured(
            f"A currency in ALLOWED_CURRENCIES is missing the key {e}."
        ) from e

    logger.error("Currency check: unsupported currency code %r", currency_code)
    raise InvalidPaymentDataError(
        f"Currency '{currency_code}' is not supported.",
        code=INVALID_CURRENCY_CODE,
    )
