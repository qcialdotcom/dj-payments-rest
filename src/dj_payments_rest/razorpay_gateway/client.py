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
    """
    Build a Razorpay API client from the configured credentials.

    A new client is created on every call.

    Returns:
        razorpay.Client: A client authenticated with RAZORPAY_KEY_ID and
        RAZORPAY_KEY_SECRET.

    Raises:
        ImproperlyConfigured: If either credential is missing or empty.
    """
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


def check_amount_in_minor_unit_is_valid(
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


def create_order(
    amount_in_minor_unit: int,
    currency: str,
    receipt: str | None = None,
    notes: dict[str, str] | None = None,
) -> RazorpayOrderSchema:
    """
    Create a Razorpay order for the given amount and currency.

    Args:
        amount_in_minor_unit (int): The order amount in the smallest currency unit
            (e.g., paise for INR, cents for USD).
        currency (str): An uppercase 3-letter ISO 4217 code listed in
            ALLOWED_CURRENCIES (e.g., "INR", "USD").
        receipt (str, optional): Your receipt number. Should be unique, max 40
            characters (not validated here). Omitted from the request if empty.
        notes (dict[str, str], optional): Extra key-value data, max 15 pairs
            (not validated here). Omitted from the request if empty.

    Returns:
        RazorpayOrderSchema: The created Razorpay order.

    Raises:
        InvalidPaymentDataError: If the currency is not supported, or the amount is
            not a positive integer of at least the currency's minimum.
        ImproperlyConfigured: If the Razorpay credentials are missing, or the
            currency config is missing its minimum amount.
        PaymentRequestRejectedError: If Razorpay rejects the request as invalid.
        PaymentGatewayError: If Razorpay returns a gateway error, or a response
            that does not match RazorpayOrderSchema.
        PaymentGatewayUnavailableError: If Razorpay returns a server error.
        PaymentError: If any other error occurs while creating the order,
            including network failures.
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
    Verify a Razorpay payment against the expected order, amount and currency.

    The signature is checked first. The payment is then fetched from Razorpay, and
    its order ID, amount and currency must match the expected values. Its status
    must be "captured".

    Args:
        razorpay_order_id (str): The Razorpay order ID.
        razorpay_payment_id (str): The Razorpay payment ID.
        razorpay_signature (str): The Razorpay payment signature.
        expected_amount_in_minor_unit (int): The expected amount in the smallest
            currency unit (e.g., paise for INR, cents for USD).
        expected_currency (str): An uppercase 3-letter ISO 4217 code listed in
            ALLOWED_CURRENCIES (e.g., "INR", "USD").

    Returns:
        bool: True if every check passes. False if the signature is invalid, any
        check fails, or an error occurs during verification (including network and
        Razorpay API errors). False therefore does not always mean that the
        payment itself failed.

    Raises:
        InvalidPaymentDataError: If the currency is not supported, or the expected
            amount is not a positive integer of at least the currency's minimum.
        ImproperlyConfigured: If the Razorpay credentials are missing, or the
            currency config is missing its minimum amount.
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
