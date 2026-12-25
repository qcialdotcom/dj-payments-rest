"""
dj_payments_rest.razorpay_gateway.webhooks
==========================================

Webhook handlers for Razorpay payment gateway.
"""

import json
import logging
from http import HTTPStatus
from typing import Any

from django.core.exceptions import ImproperlyConfigured
from django.http import JsonResponse
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.csrf import csrf_exempt
from razorpay.errors import (
    BadRequestError,
    GatewayError,
    ServerError,
    SignatureVerificationError,
)

from ..configs import settings
from ..exceptions import (
    PaymentError,
    PaymentGatewayError,
    PaymentGatewayUnavailableError,
    PaymentRequestRejectedError,
)
from .client import get_razorpay_client

logger = logging.getLogger(__name__)


@method_decorator(csrf_exempt, name="dispatch")
class RazorpayWebhookView(View):
    """
    Receive and process Razorpay webhook events.

    Only POST requests are accepted. The signature in the
    X-Razorpay-Signature header is verified before the event is processed.

    Supported events:
        - payment.captured
        - payment.failed
    """

    http_method_names = ["post"]  # noqa: RUF012

    def http_method_not_allowed(self, request, *args, **kwargs):
        return JsonResponse(
            {"error": "Invalid request method"}, status=HTTPStatus.METHOD_NOT_ALLOWED
        )

    def check(self):
        """
        Check the configuration required to process a webhook.

        Raises:
            ImproperlyConfigured: If the webhook secret is missing or empty.
        """
        if not settings.RAZORPAY.RAZORPAY_WEBHOOK_SECRET:
            raise ImproperlyConfigured(
                "Razorpay configuration is missing: RAZORPAY_WEBHOOK_SECRET."
            )

    def verify_webhook_signature(self, payload, sig_header):
        """
        Verify the webhook signature using Razorpay's utility function.

        Args:
            payload (str): The webhook payload received from Razorpay.
            sig_header (str): The signature header received from Razorpay.

        Returns:
            bool: True if the signature is valid, False otherwise.

        Raises:
            ImproperlyConfigured: If either credential is missing or empty.
            PaymentRequestRejectedError: If the webhook could not be verified due to a bad request.
            PaymentGatewayError: If the webhook could not be verified due to a payment gateway error.
            PaymentGatewayUnavailableError: If the webhook could not be verified due to Razorpay being temporarily unavailable.
            PaymentError: If an unexpected error occurs during verification.
        """
        client: Any = get_razorpay_client()

        try:
            return client.utility.verify_webhook_signature(
                payload, sig_header, settings.RAZORPAY.RAZORPAY_WEBHOOK_SECRET
            )
        except SignatureVerificationError:
            logger.exception("Razorpay webhook rejected: signature mismatch")
            return False

        except BadRequestError as e:
            logger.exception("Razorpay webhook verification failed: bad request")
            raise PaymentRequestRejectedError(
                "The webhook could not be verified because the request was invalid. Please check the payload and signature header."
            ) from e

        except GatewayError as e:
            logger.exception("Razorpay webhook verification failed: gateway error")
            raise PaymentGatewayError(
                "The webhook could not be verified because of a payment gateway error."
            ) from e

        except ServerError as e:
            logger.exception("Razorpay webhook verification failed: server error")
            raise PaymentGatewayUnavailableError(
                "The webhook could not be verified because Razorpay is temporarily unavailable."
            ) from e

        except Exception as e:
            logger.exception("Razorpay webhook verification failed: unexpected error")
            raise PaymentError(
                "Something went wrong while verifying the webhook."
            ) from e

    def handle_event(self, event_type: str, payload_dict: dict) -> JsonResponse:
        """
        Handle the Razorpay webhook event based on its type.

        Args:
            event_type (str): The type of the event (e.g., "payment.captured", "payment.failed").
            payload_dict (dict): The webhook payload received from Razorpay.

        Returns:
            JsonResponse: One of the following:
                - 200 OK: A supported event was received.
                - 400 Bad Request: The event type is not supported.

        Raises:
            KeyError: If the expected keys are not present in the payload_dict.
        """

        if event_type == "payment.captured":
            payment = payload_dict["payload"]["payment"]["entity"]
            logger.info(
                "Razorpay payment captured (order_id=%s, payment_id=%s)",
                payment["order_id"],
                payment["id"],
            )
            # TODO: Implement logic for handling the captured payment here.
            return JsonResponse({"message": "Payment captured"}, status=HTTPStatus.OK)
        elif event_type == "payment.failed":
            payment = payload_dict["payload"]["payment"]["entity"]
            logger.info(
                "Razorpay payment failed (order_id=%s, payment_id=%s)",
                payment["order_id"],
                payment["id"],
            )
            # TODO: Implement logic for handling the failed payment here.
            return JsonResponse({"message": "Payment failed"}, status=HTTPStatus.OK)
        else:
            logger.warning(f"Unhandled Razorpay webhook event: {event_type}")
            return JsonResponse(
                {"error": f"Unhandled event type: {event_type}"},
                status=HTTPStatus.BAD_REQUEST,
            )

    def post(self, request, *args, **kwargs):
        """
        Handle Razorpay webhook POST requests.

        Args:
            request (HttpRequest): The webhook request sent by Razorpay.

        Returns:
            JsonResponse: One of the following:
                - 200 OK: A supported event was received.
                - 400 Bad Request: The body is not valid UTF-8 or JSON, the
                  signature header is missing, the signature is invalid, or
                  the event type is not supported.

        Raises:
            ImproperlyConfigured: If a Razorpay credential is missing or empty.
            PaymentRequestRejectedError: If Razorpay rejects the verification request.
            PaymentGatewayError: If a gateway error occurs during verification.
            PaymentGatewayUnavailableError: If Razorpay is unavailable during verification.
            PaymentError: If verification fails unexpectedly.
        """
        self.check()

        try:
            payload = request.body.decode("utf-8")
            sig_header = request.META["HTTP_X_RAZORPAY_SIGNATURE"]
            payload_dict = json.loads(payload)
            event_type: str = payload_dict.get("event")
        except (
            UnicodeDecodeError,
            KeyError,
            json.JSONDecodeError,
            AttributeError,
            TypeError,
        ):
            return JsonResponse(
                {"error": "Invalid webhook request"},
                status=HTTPStatus.BAD_REQUEST,
            )

        if not self.verify_webhook_signature(payload, sig_header):
            return JsonResponse(
                {"error": "Invalid webhook signature"}, status=HTTPStatus.BAD_REQUEST
            )

        return self.handle_event(event_type, payload_dict)
