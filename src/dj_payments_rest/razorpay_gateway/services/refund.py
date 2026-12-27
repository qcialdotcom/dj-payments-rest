"""
dj_payments_rest.razorpay_gateway.services.refund
=================================================

Refund service for the Razorpay gateway integration.
"""

import logging
from typing import Any, Literal, cast

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.db import transaction
from pydantic import ValidationError as PydanticValidationError
from razorpay.errors import BadRequestError, GatewayError, ServerError

from ...exceptions import (
    PaymentError,
    PaymentGatewayError,
    PaymentGatewayUnavailableError,
    PaymentRequestRejectedError,
)
from ...utils.currency import check_currency_and_amount_in_minor_unit
from ..client import get_razorpay_client
from ..models import Order, Refund, RefundSpeed, RefundStatus, RefundType
from ..schemas.refund import RazorpayRefundRequestSchema, RazorpayRefundResponseSchema
from ..signals import refund_created

logger = logging.getLogger(__name__)


def create_refund(
    refund_request: RazorpayRefundRequestSchema,
) -> RazorpayRefundResponseSchema:
    """
    Create a refund for a Razorpay payment.

    Args:
        refund_request (RazorpayRefundRequestSchema): The refund request data.

    Returns:
        RazorpayRefundResponseSchema: The refund response data.

    Raises:
        InvalidPaymentDataError: If the currency or amount is invalid.
        ImproperlyConfigured: If the Razorpay credentials are missing, or the
            currency config is missing its minimum amount.
        PaymentRequestRejectedError: If Razorpay rejects the request as invalid.
        PaymentGatewayError: If Razorpay returns a gateway error or an invalid
            response.
        PaymentGatewayUnavailableError: If Razorpay returns a server error.
        PaymentError: If any other error occurs, including network failures.
    """
    check_currency_and_amount_in_minor_unit(
        refund_request.currency, refund_request.amount_in_minor_unit
    )

    client: Any = get_razorpay_client()

    try:
        response = client.payment.refund(
            refund_request.payment_id,
            refund_request.amount_in_minor_unit,
            {
                "speed": refund_request.speed,
                "receipt": refund_request.receipt,
                "notes": refund_request.notes or {},
            },
        )

        return RazorpayRefundResponseSchema.model_validate(response)

    except BadRequestError as e:
        logger.exception(
            "Razorpay rejected refund (payment_id=%s, amount_in_minor_unit=%s, currency=%s)",
            refund_request.payment_id,
            refund_request.amount_in_minor_unit,
            refund_request.currency,
        )
        raise PaymentRequestRejectedError(
            "Razorpay rejected the refund request. Please check the refund details."
        ) from e

    except GatewayError as e:
        logger.exception(
            "Razorpay gateway error during refund (payment_id=%s, amount_in_minor_unit=%s, currency=%s)",
            refund_request.payment_id,
            refund_request.amount_in_minor_unit,
            refund_request.currency,
        )
        raise PaymentGatewayError(
            "The payment gateway could not confirm the refund. Please check its status before retrying."
        ) from e

    except ServerError as e:
        logger.exception(
            "Razorpay server error during refund (payment_id=%s, amount_in_minor_unit=%s, currency=%s)",
            refund_request.payment_id,
            refund_request.amount_in_minor_unit,
            refund_request.currency,
        )
        raise PaymentGatewayUnavailableError(
            "Razorpay is temporarily unavailable. Please check the refund status before retrying."
        ) from e

    except PydanticValidationError as e:
        logger.exception(
            "Invalid Razorpay refund response (payment_id=%s, amount_in_minor_unit=%s, currency=%s)",
            refund_request.payment_id,
            refund_request.amount_in_minor_unit,
            refund_request.currency,
        )
        raise PaymentGatewayError(
            "Received an invalid response from Razorpay. The refund may have been created."
        ) from e

    except Exception as e:
        logger.exception(
            "Unexpected error during refund (payment_id=%s, amount_in_minor_unit=%s, currency=%s)",
            refund_request.payment_id,
            refund_request.amount_in_minor_unit,
            refund_request.currency,
        )
        raise PaymentError(
            "Something went wrong while creating the refund. Please check its status before retrying."
        ) from e


def initiate_refund(
    user: User,
    refund_request: RazorpayRefundRequestSchema,
    reason: str,
) -> Refund:
    """
    Create a Razorpay refund and persist it in the database.

    Args:
        user (User): The user creating the refund. Must have an email.
        refund_request (RazorpayRefundRequestSchema): The refund request data.
        reason (str): Why the refund is being issued.

    Returns:
        Refund: The saved refund.

    Raises:
        Order.DoesNotExist: If no order exists for the payment ID.
        InvalidPaymentDataError: If the currency is not supported, or the amount
            is not a positive integer of at least the currency's minimum.
        ImproperlyConfigured: If the Razorpay credentials are missing, or the
            currency config is missing its minimum amount.
        PaymentRequestRejectedError: If Razorpay rejects the refund request as
            invalid.
        PaymentGatewayError: If Razorpay returns a gateway error, or a response
            that does not match RazorpayRefundResponseSchema.
        PaymentGatewayUnavailableError: If Razorpay returns a server error.
        PaymentError: If any other error occurs while creating the refund,
            including network failures.
        ValidationError: If the order already has a refund, or the refund fails
            model validation when saved. In the second case the Razorpay refund
            has already been created.
    """
    with transaction.atomic():
        order = Order.objects.select_for_update().get(
            payment_id=refund_request.payment_id
        )

        if Refund.objects.filter(order=order).exists():
            raise ValidationError("This order already has a refund.")

        response = create_refund(refund_request)

        refund = Refund.objects.create(
            order=order,
            created_by=user,
            created_by_email=user.email,
            razorpay_refund_id=response.id,
            amount_in_minor_unit=response.amount_in_minor_unit,
            currency=response.currency,
            refund_type=(
                RefundType.FULL
                if response.amount_in_minor_unit == order.amount_in_minor_unit
                else RefundType.PARTIAL
            ),
            status={
                "pending": RefundStatus.CREATED,
                "processed": RefundStatus.SUCCESSFUL,
                "failed": RefundStatus.FAILED,
            }[response.status],
            speed_requested=RefundSpeed.from_razorpay(response.speed_requested),
            speed_processed=RefundSpeed.from_razorpay(response.speed_processed),
            receipt=response.receipt,
            notes=response.notes,
            reason=reason,
        )

        refund_created.send_robust(
            sender=Refund,
            email=order.snapshot_email,
            order_id=order.order_id,
            razorpay_refund_id=refund.razorpay_refund_id,
        )

    return refund


def retry_initiate_refund(
    refund: Refund,
    speed: Literal["normal", "optimum"],
) -> Refund:
    """
    Retry a failed refund using its saved details.

    Args:
        refund (Refund): The failed refund to retry.
        speed (str): "normal" or "optimum" (instant).

    Returns:
        Refund: The updated refund.

    Raises:
        Refund.DoesNotExist: If the refund no longer exists.
        InvalidPaymentDataError: If the currency is not supported, or the amount
            is not a positive integer of at least the currency's minimum.
        ImproperlyConfigured: If the Razorpay credentials are missing, or the
            currency config is missing its minimum amount.
        PaymentRequestRejectedError: If Razorpay rejects the refund request as
            invalid.
        PaymentGatewayError: If Razorpay returns a gateway error, or a response
            that does not match RazorpayRefundResponseSchema.
        PaymentGatewayUnavailableError: If Razorpay returns a server error.
        PaymentError: If any other error occurs while creating the refund,
            including network failures.
        ValidationError: If the refund status is not failed, or the refund fails
            model validation when saved. In the second case the Razorpay refund
            has already been created.
    """
    with transaction.atomic():
        refund = Refund.objects.select_for_update().get(pk=refund.pk)

        if refund.status != RefundStatus.FAILED:
            raise ValidationError("Only a failed refund can be retried.")

        response = create_refund(
            RazorpayRefundRequestSchema(
                payment_id=cast(str, refund.order.payment_id),
                amount_in_minor_unit=refund.amount_in_minor_unit,
                currency=refund.currency,
                speed=speed,
                notes=refund.notes,
            )
        )

        refund.razorpay_refund_id = response.id
        refund.speed_requested = RefundSpeed.from_razorpay(response.speed_requested)
        refund.speed_processed = RefundSpeed.from_razorpay(response.speed_processed)
        refund.status = {
            "pending": RefundStatus.CREATED,
            "processed": RefundStatus.SUCCESSFUL,
            "failed": RefundStatus.FAILED,
        }[response.status]
        refund.save()

        refund_created.send_robust(
            sender=Refund,
            email=refund.order.snapshot_email,
            order_id=refund.order.order_id,
            razorpay_refund_id=refund.razorpay_refund_id,
        )

    return refund
