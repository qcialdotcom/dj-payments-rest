"""
dj_payments_rest.razorpay_gateway.services.order
================================================

Services for creating, verifying, and capturing Razorpay orders and payments.
"""

import logging
from typing import Any

from django.contrib.auth.models import User
from django.db import transaction
from pydantic import ValidationError as PydanticValidationError
from razorpay.errors import (
    BadRequestError,
    GatewayError,
    ServerError,
    SignatureVerificationError,
)

from ...exceptions import (
    PaymentError,
    PaymentGatewayError,
    PaymentGatewayUnavailableError,
    PaymentRequestRejectedError,
)
from ...utils.currency import check_currency_and_amount_in_minor_unit
from ..client import get_razorpay_client
from ..models.order import Order, OrderStatus
from ..schemas.order import RazorpayOrderResponseSchema, RazorpayOrderSchema
from ..signals import (
    order_created,
    order_verification_failed,
    order_verified_successfully,
)

logger = logging.getLogger(__name__)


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

    check_currency_and_amount_in_minor_unit(currency, amount_in_minor_unit)

    data = {
        "amount": amount_in_minor_unit,
        "currency": currency.upper(),
    }

    if receipt:
        data["receipt"] = receipt

    if notes:
        data["notes"] = notes

    client: Any = get_razorpay_client()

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
        PaymentRequestRejectedError: If Razorpay rejects the verification request
            as invalid (BadRequestError).
        PaymentGatewayError: If Razorpay returns a gateway error during verification
            (GatewayError).
        PaymentGatewayUnavailableError: If Razorpay returns a server error during
            verification (ServerError).
        PaymentError: If any other error occurs during verification, including
            network failures.
    """

    check_currency_and_amount_in_minor_unit(
        expected_currency, expected_amount_in_minor_unit
    )

    client: Any = get_razorpay_client()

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

    except BadRequestError as e:
        logger.exception(
            "Razorpay rejected payment verification (order_id=%s, payment_id=%s)",
            razorpay_order_id,
            razorpay_payment_id,
        )
        raise PaymentRequestRejectedError(
            "Razorpay could not verify this payment because the request was invalid. Please check the payment details."
        ) from e

    except GatewayError as e:
        logger.exception(
            "Razorpay gateway error during payment verification (order_id=%s, payment_id=%s)",
            razorpay_order_id,
            razorpay_payment_id,
        )
        raise PaymentGatewayError(
            "The payment gateway could not verify this payment. Please try again."
        ) from e

    except ServerError as e:
        logger.exception(
            "Razorpay server error during payment verification (order_id=%s, payment_id=%s)",
            razorpay_order_id,
            razorpay_payment_id,
        )
        raise PaymentGatewayUnavailableError(
            "Razorpay is temporarily unavailable and could not verify this payment. Please try again later."
        ) from e

    except Exception as e:
        logger.exception(
            "Unexpected error during payment verification (order_id=%s, payment_id=%s)",
            razorpay_order_id,
            razorpay_payment_id,
        )
        raise PaymentError(
            "Something went wrong while verifying the payment. Please try again."
        ) from e


def initiate_checkout(
    user: User,
    amount_in_minor_unit: int,
    currency: str,
    receipt: str | None = None,
    notes: dict[str, str] | None = None,
    extra_data: dict[Any, Any] | None = None,
) -> RazorpayOrderResponseSchema:
    """
    Create a Razorpay order and persist it in the database.

    Args:
        user (User): The user for whom the order is being created.
        amount_in_minor_unit (int): The payment amount in the smallest currency unit
            (e.g., paise for INR, cents for USD).
        currency (str): The 3-letter ISO 4217 currency code (e.g., "INR", "USD").
        receipt (str, optional): Your receipt number. Should be unique, max 40
            characters.
        notes (dict[str, str], optional): Extra key-value data sent to Razorpay and
            stored on the order, max 15 pairs.
        extra_data (dict, optional): Additional JSON-serializable data, stored only
            in the database.

    Returns:
        RazorpayOrderResponseSchema: The created Razorpay order details.

    Raises:
        InvalidPaymentDataError: If the currency is not supported, or the amount is
            not a positive integer of at least the currency's minimum.
        ImproperlyConfigured: If the Razorpay credentials are missing, or the
            currency config is missing its minimum amount.
        PaymentRequestRejectedError: If Razorpay rejects the request as invalid.
        PaymentGatewayError: If Razorpay returns a gateway error or an invalid
            response.
        PaymentGatewayUnavailableError: If Razorpay returns a server error.
        PaymentError: If any other error occurs while creating the Razorpay order,
            including network failures.
        ValidationError: If the order fails model validation when saved. The
            Razorpay order has already been created at this point.
    """

    check_currency_and_amount_in_minor_unit(currency, amount_in_minor_unit)

    razorpay_order = create_order(amount_in_minor_unit, currency, receipt, notes)

    with transaction.atomic():
        Order.objects.create(
            user=user,
            snapshot_email=user.email,
            order_id=razorpay_order.id,
            amount_in_minor_unit=amount_in_minor_unit,
            currency=currency.upper(),
            receipt=receipt,
            notes=notes or {},
            extra_data=extra_data or {},
        )

    order_created.send_robust(sender=Order, user=user, order_id=razorpay_order.id)

    return RazorpayOrderResponseSchema(
        order_id=razorpay_order.id,
        amount=razorpay_order.amount_in_minor_unit,
        currency=razorpay_order.currency,
    )


def complete_checkout(
    user: User,
    razorpay_order_id: str,
    razorpay_payment_id: str,
    razorpay_signature: str,
) -> bool:
    """
    Verify the Razorpay payment signature and update the transaction status.

    Args:
        user (User): The user for whom the payment is being verified.
        razorpay_order_id (str): The Razorpay order ID.
        razorpay_payment_id (str): The Razorpay payment ID.
        razorpay_signature (str): The Razorpay payment signature.

    Returns:
        bool: True if the payment is verified and the order is PAID. False if the
        order does not exist for this user, verification fails, or the order has
        been refunded.

    Raises:
        InvalidPaymentDataError: If the currency code is not supported or if the amount is not valid for the given currency.
        ImproperlyConfigured: If the Razorpay credentials are missing, or the matching currency config is missing "gateway_minimum_allowed_amount_in_minor_unit".
        PaymentRequestRejectedError: If Razorpay rejects the verification request as invalid.
        PaymentGatewayError: If Razorpay returns a gateway error during verification.
        PaymentGatewayUnavailableError: If Razorpay returns a server error during verification.
        PaymentError: If any other error occurs during verification, including network failures.
    """

    try:
        order_obj = Order.objects.get(order_id=razorpay_order_id, user=user)
    except Order.DoesNotExist:
        return False

    is_verified = verify_payment(
        razorpay_order_id,
        razorpay_payment_id,
        razorpay_signature,
        order_obj.amount_in_minor_unit,
        order_obj.currency,
    )

    if not is_verified:
        with transaction.atomic():
            # re-read with a lock: the webhook may have changed the status
            order_obj = Order.objects.select_for_update().get(pk=order_obj.pk)
            if order_obj.status == OrderStatus.CREATED:
                order_obj.status = OrderStatus.FAILED
                order_obj.save()
                order_verification_failed.send_robust(
                    sender=Order, user=user, order_id=razorpay_order_id
                )

        return False

    with transaction.atomic():
        order_obj = Order.objects.select_for_update().get(pk=order_obj.pk)

        if order_obj.status != OrderStatus.REFUNDED:
            # if payment_id is already set means the webhook has already processed this payment
            first_completion = order_obj.payment_id is None
            if first_completion:
                order_obj.payment_id = razorpay_payment_id
                order_obj.status = OrderStatus.PAID

            # check if the payment_id matches the one in the webhook, if so update the signature
            if order_obj.payment_id == razorpay_payment_id:
                order_obj.signature = razorpay_signature

            order_obj.save()

            if first_completion:
                order_verified_successfully.send_robust(
                    sender=Order, user=user, order_id=razorpay_order_id
                )

    return order_obj.status == OrderStatus.PAID
