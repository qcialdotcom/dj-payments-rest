"""
dj_payments_rest.exceptions
===========================

Exceptions for the dj_payments_rest package.

Works with both plain Django views and Django REST framework views.
"""

from .constants import (
    INVALID_PAYMENT_DATA,
    PAYMENT_ERROR,
    PAYMENT_GATEWAY_ERROR,
    PAYMENT_GATEWAY_UNAVAILABLE,
    PAYMENT_REQUEST_REJECTED,
)


class PaymentError(Exception):
    """Base exception for all dj_payments_rest errors."""

    status_code = 500
    code = PAYMENT_ERROR
    message = "A payment error occurred."

    def __init__(self, message: str | None = None, code: str | None = None):
        self.message = message or self.message
        self.code = code or self.code
        super().__init__(f"{self.code}: {self.message}")


class InvalidPaymentDataError(PaymentError):
    """The amount, currency or other input is invalid."""

    status_code = 400
    code = INVALID_PAYMENT_DATA
    message = "Invalid payment data."


class PaymentGatewayError(PaymentError):
    """The payment gateway failed or returned an unexpected response."""

    status_code = 502
    code = PAYMENT_GATEWAY_ERROR
    message = "The payment gateway returned an error."


class PaymentGatewayUnavailableError(PaymentGatewayError):
    """The payment gateway could not be reached or had a server error."""

    status_code = 503
    code = PAYMENT_GATEWAY_UNAVAILABLE
    message = "The payment gateway is temporarily unavailable."


class PaymentRequestRejectedError(PaymentError):
    """The payment gateway rejected the request."""

    status_code = 400
    code = PAYMENT_REQUEST_REJECTED
    message = "The payment request was rejected."
