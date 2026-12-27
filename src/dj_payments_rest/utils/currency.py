"""
dj_payments_rest.utils.currency
===============================

Currency helpers for dj_payments_rest.
"""

import logging
from decimal import Decimal

from django.core.exceptions import ImproperlyConfigured, ValidationError

from ..configs import settings
from ..constants import INVALID_CURRENCY_CODE
from ..exceptions import InvalidPaymentDataError
from ..validators import validate_currency_code

logger = logging.getLogger(__name__)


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


def _check_currency_and_get_minimum_amount_allowed_in_minor_unit(
    currency_code: str,
) -> int:
    """
    Validate a currency code and return its minimum allowed amount.

    Args:
        currency_code (str): An uppercase 3-letter ISO 4217 code listed in
            ALLOWED_CURRENCIES (e.g., "INR", "USD"). Matching is case-sensitive.

    Returns:
        int: The gateway's minimum allowed amount for the currency, in minor units.

    Raises:
        InvalidPaymentDataError: If the currency code is not supported.
        ImproperlyConfigured: If the matching currency config is missing
            "gateway_minimum_allowed_amount_in_minor_unit".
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


def _check_amount_in_minor_unit_is_valid(
    amount_in_minor_unit: int,
    minimum_amount_in_minor_unit: int,
    expected_currency: str,
) -> None:
    """
    Validate that an amount is a positive integer and meets the minimum.

    Args:
        amount_in_minor_unit (int): The amount in the smallest currency unit
            (e.g., paise for INR, cents for USD).
        minimum_amount_in_minor_unit (int): The minimum allowed amount for the
            currency, in minor units.
        expected_currency (str): The 3-letter ISO 4217 currency code. Used only
            for logging.

    Raises:
        InvalidPaymentDataError: If the amount is not an integer, is not positive,
            or is less than the minimum allowed amount.
    """
    if (
        not isinstance(amount_in_minor_unit, int)
        or amount_in_minor_unit < minimum_amount_in_minor_unit
        or amount_in_minor_unit <= 0
    ):
        logger.error(
            "Invalid expected amount (in minor unit) for payment verification: %s (minimum allowed: %s) in currency %s",
            amount_in_minor_unit,
            minimum_amount_in_minor_unit,
            expected_currency,
        )
        raise InvalidPaymentDataError(
            f"Amount (in minor unit) '{amount_in_minor_unit}' is less than the minimum"
            f" allowed amount (in minor unit) '{minimum_amount_in_minor_unit}'."
        )


def check_currency_and_amount_in_minor_unit(
    currency_code: str,
    amount_in_minor_unit: int,
) -> None:
    """
    Validate a currency code and an amount in minor units.

    Args:
        currency_code (str): An uppercase 3-letter ISO 4217 code listed in
            ALLOWED_CURRENCIES (e.g., "INR", "USD"). Matching is case-sensitive.
        amount_in_minor_unit (int): The amount in the smallest currency unit
            (e.g., paise for INR, cents for USD).

    Raises:
        InvalidPaymentDataError: If the currency code is not supported or if the
            amount is not valid for the given currency.
        ImproperlyConfigured: If the matching currency config is missing
            "gateway_minimum_allowed_amount_in_minor_unit".
    """
    minimum_amount_in_minor_unit = (
        _check_currency_and_get_minimum_amount_allowed_in_minor_unit(currency_code)
    )
    _check_amount_in_minor_unit_is_valid(
        amount_in_minor_unit,
        minimum_amount_in_minor_unit,
        expected_currency=currency_code,
    )


def get_major_unit_amount_from_minor_unit(
    amount_in_minor_unit: int, currency_code: str
) -> Decimal:
    """
    Convert an amount in minor units to major units.

    Args:
        amount_in_minor_unit (int): The amount in the smallest currency unit (e.g., paise for INR, cents for USD).
        currency_code (str): An uppercase 3-letter ISO 4217 code listed in ALLOWED_CURRENCIES (e.g., "INR", "USD"). Matching is case-sensitive.

    Returns:
        Decimal: The amount in major units (e.g., rupees for INR, dollars for USD).

    Raises:
        InvalidPaymentDataError: If the currency code is not supported.
        ImproperlyConfigured: If the matching currency config is missing "subunit_per_unit".
    """

    check_currency_and_amount_in_minor_unit(currency_code, amount_in_minor_unit)

    # The check above guarantees that a matching currency exists.
    currency = next(
        item
        for item in settings.SETTINGS.ALLOWED_CURRENCIES
        if item["code"] == currency_code
    )

    try:
        subunit_per_unit = currency["subunit_per_unit"]
        decimal_places = currency["decimal_places"]
    except KeyError as e:
        logger.exception("Currency conversion: missing key in ALLOWED_CURRENCIES")
        raise ImproperlyConfigured(
            f"A currency in ALLOWED_CURRENCIES is missing the key {e}."
        ) from e

    value = Decimal(amount_in_minor_unit) / Decimal(subunit_per_unit)
    return value.quantize(Decimal(1).scaleb(-decimal_places))
