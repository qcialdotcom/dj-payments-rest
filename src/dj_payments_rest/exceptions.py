"""
dj_payments_rest.exceptions
===========================

Exceptions for the dj_payments_rest package.

Works with both plain Django views and Django REST framework views.
"""

from rest_framework import status

from .constants import (
    INVALID_PAYMENT_DATA,
    PAYMENT_ERROR,
    PAYMENT_GATEWAY_ERROR,
    PAYMENT_GATEWAY_UNAVAILABLE,
    PAYMENT_REQUEST_REJECTED,
)


class PaymentError(Exception):
    """Base exception for all dj_payments_rest errors."""

    status_code: int = status.HTTP_500_INTERNAL_SERVER_ERROR
    code: str = PAYMENT_ERROR
    message: str = "Something went wrong while processing the payment."

    def __init__(
        self,
        message: str | None = None,
        code: str | None = None,
        status_code: int | None = None,
    ):
        self.message = message or self.message
        self.code = code or self.code
        self.status_code = status_code or self.status_code
        super().__init__(f"{self.code}: {self.message}")


class InvalidPaymentDataError(PaymentError):
    """The amount, currency or other input is invalid."""

    status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
    code = INVALID_PAYMENT_DATA
    message = "Invalid payment data. Please check the amount and currency."


class PaymentGatewayError(PaymentError):
    """The payment gateway failed or returned an unexpected response."""

    status_code = status.HTTP_502_BAD_GATEWAY
    code = PAYMENT_GATEWAY_ERROR
    message = "The payment gateway returned an error. Please check the payment status before retrying."


class PaymentGatewayUnavailableError(PaymentGatewayError):
    """The payment gateway could not be reached or had a server error."""

    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    code = PAYMENT_GATEWAY_UNAVAILABLE
    message = "The payment gateway is unavailable. Please check the payment status before retrying."


class PaymentRequestRejectedError(PaymentError):
    """The payment gateway rejected the request."""

    status_code = status.HTTP_502_BAD_GATEWAY
    code = PAYMENT_REQUEST_REJECTED
    message = (
        "The payment gateway rejected the request. Please check the payment details."
    )
