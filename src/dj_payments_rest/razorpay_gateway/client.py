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
    SignatureVerificationError,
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


def check_amount_in_minor_unit_is_valid(
    amount_in_minor_unit: int,
    minimum_amount_in_minor_unit: int,
    expected_currency: str,
) -> None:
    """
    Args:
        amount_in_minor_unit (int): The amount in the smallest currency unit (e.g., paise for INR, cents for USD).
        minimum_amount_in_minor_unit (int): The minimum allowed amount in the smallest currency unit for the specified currency.
        expected_currency (str): The expected 3-letter ISO 4217 currency code (e.g., "INR", "USD").

    Raises:
        InvalidPaymentDataError: if  ammount_in_minor_unit is not a positive integer or if it is less than the minimum allowed amount for the specified currency.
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

    check_amount_in_minor_unit_is_valid(
        amount_in_minor_unit,
        minimum_amount_in_minor_unit,
        currency,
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


def verify_payment(
    razorpay_order_id: str,
    razorpay_payment_id: str,
    razorpay_signature: str,
    expected_amount_in_minor_unit: int,
    expected_currency: str,
) -> bool:
    """
    Verify the payment details received from Razorpay.

    Args:
        razorpay_order_id (str): The Razorpay order ID.
        razorpay_payment_id (str): The Razorpay payment ID.
        razorpay_signature (str): The Razorpay payment signature.
        expected_amount_in_minor_unit (int): The expected payment amount in the smallest currency unit (e.g., paise for INR, cents for USD).
        expected_currency (str): The expected 3-letter ISO 4217 currency code (e.g., "INR", "USD").

    Returns:
        bool: True if the payment is verified successfully, False otherwise.

    Raises:
        InvalidPaymentDataError: If the expected_amount_in_minor_unit is not a positive integer or if the expected_currency is not supported.
        ImproperlyConfigured: If the Razorpay API keys and "ALLOWED_CURRENCIES" are not properly configured.
    """

    minimum_amount_in_minor_unit = (
        check_currency_and_get_minimum_amount_allowed_in_minor_unit(expected_currency)
    )

    check_amount_in_minor_unit_is_valid(
        expected_amount_in_minor_unit,
        minimum_amount_in_minor_unit,
        expected_currency,
    )

    client = get_razorpay_client()

    try:
        # Verify payment signature
        client.utility.verify_payment_signature(
            {
                "razorpay_order_id": razorpay_order_id,
                "razorpay_payment_id": razorpay_payment_id,
                "razorpay_signature": razorpay_signature,
            }
        )

        # Fetch payment details from Razorpay
        payment = client.payment.fetch(razorpay_payment_id)

        # Verify order ID
        if payment.get("order_id") != razorpay_order_id:
            logger.warning(
                "Order ID mismatch (order_id=%s, payment_id=%s, expected_order_id=%s, received_order_id=%s)",
                razorpay_order_id,
                razorpay_payment_id,
                razorpay_order_id,
                payment.get("order_id"),
            )
            return False

        # Verify amount (in minor unit)
        if payment.get("amount") != expected_amount_in_minor_unit:
            logger.warning(
                "Amount mismatch (order_id=%s, payment_id=%s, expected_amount_in_minor_unit=%s, received_amount_in_minor_unit=%s)",
                razorpay_order_id,
                razorpay_payment_id,
                expected_amount_in_minor_unit,
                payment.get("amount"),
            )
            return False

        # Verify currency
        if payment.get("currency") != expected_currency.upper():
            logger.warning(
                "Currency mismatch (order_id=%s, payment_id=%s, expected_currency=%s, received_currency=%s)",
                razorpay_order_id,
                razorpay_payment_id,
                expected_currency.upper(),
                payment.get("currency"),
            )
            return False

        # Verify payment status
        if payment.get("status") != "captured":
            logger.warning(
                "Payment not captured (order_id=%s, payment_id=%s, expected_status=captured, received_status=%s)",
                razorpay_order_id,
                razorpay_payment_id,
                payment.get("status"),
            )
            return False

        return True

    except SignatureVerificationError:
        logger.exception(
            "Payment signature verification failed (order_id=%s, payment_id=%s)",
            razorpay_order_id,
            razorpay_payment_id,
        )
        return False

    except Exception:
        logger.exception(
            "Payment verification failed (order_id=%s, payment_id=%s, expected_amount_in_minor_unit=%s, expected_currency=%s)",
            razorpay_order_id,
            razorpay_payment_id,
            expected_amount_in_minor_unit,
            expected_currency,
        )
        return False
