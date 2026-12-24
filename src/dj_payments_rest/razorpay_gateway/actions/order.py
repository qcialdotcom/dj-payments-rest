"""
dj_payments_rest.razorpay_gateway.actions.order
===============================================

Actions for creating and verifying Razorpay orders and payments with database persistence.
"""

from typing import Any

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.db import transaction

from ...utils.currency import check_currency_and_amount_in_minor_unit
from ..models.order import Order, OrderStatus
from ..schemas.order import RazorpayOrderResponseSchema
from ..services.order import create_order, verify_payment
from ..signals import (
    order_created,
    order_verification_failed,
    order_verified_successfully,
)


def create_razorpay_order(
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


def verify_razorpay_payment(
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
        bool: True if the payment is verified and the transaction is updated successfully, False otherwise.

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
            if order_obj.status == OrderStatus.CREATED:
                order_obj.status = OrderStatus.FAILED
                order_obj.save()

        order_verification_failed.send_robust(
            sender=Order, user=user, order_id=razorpay_order_id
        )

        return False

    try:
        with transaction.atomic():
            order_obj = Order.objects.select_for_update().get(pk=order_obj.pk)
            if order_obj.status != OrderStatus.CREATED:
                return False
            order_obj.payment_id = razorpay_payment_id
            order_obj.signature = razorpay_signature
            order_obj.status = OrderStatus.PAID
            order_obj.save()
    except ValidationError:
        return False

    order_verified_successfully.send_robust(
        sender=Order, user=user, order_id=razorpay_order_id
    )

    return True
