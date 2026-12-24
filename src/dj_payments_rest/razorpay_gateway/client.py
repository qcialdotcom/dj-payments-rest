"""
dj_payments_rest.razorpay_gateway.client
========================================

Razorpay API client configuration.
"""

import logging

import razorpay
from django.core.exceptions import ImproperlyConfigured, ValidationError
from pydantic import ValidationError as PydanticValidationError
from razorpay.errors import (
    BadRequestError,
    GatewayError,
    ServerError,
)

from ..configs import settings
from ..constants import INVALID_CURRENCY_CODE
from ..exceptions import (
    InvalidPaymentDataError,
    PaymentError,
    PaymentGatewayError,
    PaymentGatewayUnavailableError,
    PaymentRequestRejectedError,
)
from ..validators import validate_currency_code
from .schema import RazorpayOrderSchema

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


def create_order(
    amount_in_minor_unit: int,
    currency: str,
    receipt: str | None = None,
    notes: dict[str, str] | None = None,
) -> RazorpayOrderSchema:
    """
    Create a Razorpay order with the specified amount and currency.

    Args:
        amount (int): The amount for the order in the smallest currency unit (e.g., paise for INR, cents for USD etc.).
        currency (str): The currency code (e.g., 'INR', 'USD' etc.).
        receipt (str, optional): Your receipt number. Unique, max 40 characters.
        notes (dict[str, str], optional): Extra key-value data, max 15 pairs.

    Returns:
        RazorpayOrderSchema: The created Razorpay order details.

    Raises:
        InvalidPaymentDataError: If the amount is not a positive integer or if the currency is not supported.
        ImproperlyConfigured: If the Razorpay API keys and "ALLOWED_CURRENCIES" are not properly configured.
        PaymentRequestRejectedError: If the request sent to Razorpay is invalid.
        PaymentGatewayError: If Razorpay returns a gateway error or an invalid response.
        PaymentGatewayUnavailableError: If Razorpay has a server error.
        PaymentError: If an unexpected error occurs.
    """

    minimum_amount_in_minor_unit = (
        check_currency_and_get_minimum_amount_allowed_in_minor_unit(currency)
    )

    if (
        not isinstance(amount_in_minor_unit, int)
        or amount_in_minor_unit < minimum_amount_in_minor_unit
    ):
        raise InvalidPaymentDataError(
            f"Amount (in minor unit) '{amount_in_minor_unit}' is less than the minimum"
            f" allowed amount (in minor unit) '{minimum_amount_in_minor_unit}'."
        )

    data = {
        "amount": amount_in_minor_unit,
        "currency": currency.upper(),
    }

    if receipt:
        data["receipt"] = receipt

    if notes:
        data["notes"] = notes

    client = get_razorpay_client()

    try:
        return RazorpayOrderSchema.model_validate(client.order.create(data=data))

    except BadRequestError as e:
        logger.exception(
            "Razorpay rejected order creation (amount_in_minor_unit=%s, currency=%s, receipt=%s)",
            amount_in_minor_unit,
            currency,
            receipt,
        )
        raise PaymentRequestRejectedError(
            "Razorpay rejected the order request. Please check the order details."
        ) from e

    except GatewayError as e:
        logger.exception(
            "Razorpay gateway error during order creation (amount_in_minor_unit=%s, currency=%s, receipt=%s)",
            amount_in_minor_unit,
            currency,
            receipt,
        )
        raise PaymentGatewayError(
            "The payment gateway could not create the order. Please try again."
        ) from e

    except ServerError as e:
        logger.exception(
            "Razorpay server error during order creation (amount_in_minor_unit=%s, currency=%s, receipt=%s)",
            amount_in_minor_unit,
            currency,
            receipt,
        )
        raise PaymentGatewayUnavailableError(
            "Razorpay is temporarily unavailable. Please try again later."
        ) from e

    except PydanticValidationError as e:
        logger.exception(
            "Invalid Razorpay order response (amount_in_minor_unit=%s, currency=%s, receipt=%s)",
            amount_in_minor_unit,
            currency,
            receipt,
        )
        raise PaymentGatewayError(
            "Received an invalid response from Razorpay while creating the order."
        ) from e

    except Exception as e:
        logger.exception(
            "Unexpected error during Razorpay order creation (amount_in_minor_unit=%s, currency=%s, receipt=%s)",
            amount_in_minor_unit,
            currency,
            receipt,
        )
        raise PaymentError(
            "Something went wrong while creating the order. Please try again."
        ) from e
