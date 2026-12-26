"""
dj_payments_rest.razorpay_gateway.services.refund
=================================================

Refund service for the Razorpay gateway integration.
"""

import logging
from typing import Any

from django.contrib.auth.models import User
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
from ..schemas.refund import RazorpayRefundRequestSchema, RazorpayRefundResponseSchema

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
