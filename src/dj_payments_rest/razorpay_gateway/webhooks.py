"""
dj_payments_rest.razorpay_gateway.webhooks
==========================================

Webhook handlers for Razorpay payment gateway.
"""

import json
import logging
from http import HTTPStatus
from typing import Any

from django.core.exceptions import ImproperlyConfigured, ValidationError
from django.db import transaction
from django.http import JsonResponse
from django.utils import timezone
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
from .models import (
    Order,
    OrderStatus,
    Refund,
    RefundSpeed,
    RefundStatus,
    RefundType,
    RejectedRefund,
)
from .signals import (
    order_verification_failed,
    order_verified_successfully,
    refund_created,
    refund_not_saved,
    refund_processing_failed,
    refund_speed_changed,
    refund_successfully_processed,
)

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
        - refund.created
        - refund.processed
        - refund.failed
        - refund.speed_changed
    """

    http_method_names = ["post"]  # noqa: RUF012

    def http_method_not_allowed(self, request, *args, **kwargs):
        return JsonResponse(
            {"error": "Invalid request method"}, status=HTTPStatus.METHOD_NOT_ALLOWED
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
                - 404 Not Found: The order does not exist.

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
        Route a verified Razorpay webhook event to its handler.

        To support more events, override this method, handle the new event
        types, and delegate all others to ``super().handle_event()``.

        Args:
            event_type (str): The type of the event (e.g., "payment.captured").
            payload_dict (dict): The webhook payload received from Razorpay.

        Returns:
            JsonResponse: The response from the matching handler, or
            400 Bad Request if the event type is not supported.

        Raises:
            KeyError: If the expected keys are not present in the payload_dict.
        """
        if event_type == "payment.captured":
            return self.handle_payment_captured(payload_dict)
        if event_type == "payment.failed":
            return self.handle_payment_failed(payload_dict)
        if event_type == "refund.created":
            return self.handle_refund_created(payload_dict)
        if event_type == "refund.processed":
            return self.handle_refund_processed(payload_dict)
        if event_type == "refund.failed":
            return self.handle_refund_failed(payload_dict)
        if event_type == "refund.speed_changed":
            return self.handle_refund_speed_changed(payload_dict)
        return self.handle_unknown_event(event_type, payload_dict)

    def handle_unknown_event(self, event_type: str, payload_dict: dict) -> JsonResponse:
        """Handle any event type that has no handler."""
        logger.warning("Unhandled Razorpay webhook event: %s", event_type)
        return JsonResponse(
            {"error": f"Unhandled event type: {event_type}"},
            status=HTTPStatus.BAD_REQUEST,
        )

    def handle_payment_captured(self, payload_dict: dict) -> JsonResponse:
        """
        Handle the "payment.captured" event.

        Args:
            payload_dict (dict): The webhook payload received from Razorpay.

        Returns:
            JsonResponse: 200 OK on successful handling, or 404 Not Found if
            the order does not exist.
        """
        payment = payload_dict["payload"]["payment"]["entity"]
        order_id = payment.get("order_id")
        payment_id = payment.get("id")
        amount_in_minor_unit = payment.get("amount")
        currency = payment.get("currency")
        logger.info(
            "Razorpay payment captured (order_id=%s, payment_id=%s, amount_in_minor_unit=%s, currency=%s)",
            order_id,
            payment_id,
            amount_in_minor_unit,
            currency,
        )

        with transaction.atomic():
            try:
                order = Order.objects.select_for_update().get(order_id=order_id)
            except Order.DoesNotExist:
                logger.warning("Order not found (order_id=%s)", order_id)
                return JsonResponse(
                    {"error": "Order not found"}, status=HTTPStatus.NOT_FOUND
                )

            if (
                order.amount_in_minor_unit == amount_in_minor_unit
                and order.currency == currency
                # FAILED is allowed: a retry on the same order can succeed
                and order.status in (OrderStatus.CREATED, OrderStatus.FAILED)
            ):
                order.payment_id = payment_id
                order.status = OrderStatus.PAID
                order.save()
                order_verified_successfully.send_robust(
                    sender=Order, email=order.snapshot_email, order_id=order_id
                )

        return JsonResponse({"message": "Payment captured"}, status=HTTPStatus.OK)

    def handle_payment_failed(self, payload_dict: dict) -> JsonResponse:
        """
        Handle the "payment.failed" event.

        Args:
            payload_dict (dict): The webhook payload received from Razorpay.

        Returns:
            JsonResponse: 200 OK on successful handling, or 404 Not Found if
            the order does not exist.
        """
        payment = payload_dict["payload"]["payment"]["entity"]
        order_id = payment.get("order_id")
        payment_id = payment.get("id")
        amount_in_minor_unit = payment.get("amount")
        currency = payment.get("currency")
        logger.info(
            "Razorpay payment failed (order_id=%s, payment_id=%s, amount_in_minor_unit=%s, currency=%s)",
            order_id,
            payment_id,
            amount_in_minor_unit,
            currency,
        )

        with transaction.atomic():
            try:
                order = Order.objects.select_for_update().get(order_id=order_id)
            except Order.DoesNotExist:
                logger.warning("Order not found (order_id=%s)", order_id)
                return JsonResponse(
                    {"error": "Order not found"}, status=HTTPStatus.NOT_FOUND
                )

            if (
                order.amount_in_minor_unit == amount_in_minor_unit
                and order.currency == currency
                # never overwrite PAID or REFUNDED
                and order.status == OrderStatus.CREATED
            ):
                order.status = OrderStatus.FAILED
                order.save()
                order_verification_failed.send_robust(
                    sender=Order, email=order.snapshot_email, order_id=order_id
                )

        return JsonResponse({"message": "Payment failed"}, status=HTTPStatus.OK)

    def handle_refund_created(self, payload_dict: dict) -> JsonResponse:
        """
        Handle the "refund.created" event.

        Creates the record for a refund that is not in the database, such as one
        made from the Razorpay Dashboard.

        Args:
            payload_dict (dict): The webhook payload received from Razorpay.

        Returns:
            JsonResponse: 200 OK on successful handling, or 404 Not Found if
            the order does not exist.
        """
        refund_data = payload_dict["payload"]["refund"]["entity"]
        razorpay_refund_id = refund_data.get("id")
        payment_id = refund_data.get("payment_id")
        amount_in_minor_unit = refund_data.get("amount")
        currency = refund_data.get("currency")
        logger.info(
            "Razorpay refund created (razorpay_refund_id=%s, payment_id=%s)",
            razorpay_refund_id,
            payment_id,
        )

        with transaction.atomic():
            try:
                # The lock waits for initiate_refund to finish saving its refund
                order = Order.objects.select_for_update().get(payment_id=payment_id)
            except Order.DoesNotExist:
                logger.warning("Order not found (payment_id=%s)", payment_id)
                return JsonResponse(
                    {"error": "Order not found"}, status=HTTPStatus.NOT_FOUND
                )

            if Refund.objects.filter(razorpay_refund_id=razorpay_refund_id).exists():
                pass  # already saved by us
            elif (
                order.status != OrderStatus.PAID
                or Refund.objects.filter(order=order).exists()
            ):
                logger.warning(
                    "Refund not saved (razorpay_refund_id=%s, payment_id=%s)",
                    razorpay_refund_id,
                    payment_id,
                )
            else:
                try:
                    Refund.objects.create(
                        order=order,
                        created_by=None,
                        created_by_email=settings.RAZORPAY.RAZORPAY_DASHBOARD_ACTOR_EMAIL,
                        razorpay_refund_id=razorpay_refund_id,
                        amount_in_minor_unit=amount_in_minor_unit,
                        currency=currency,
                        refund_type=(
                            RefundType.FULL
                            if amount_in_minor_unit == order.amount_in_minor_unit
                            else RefundType.PARTIAL
                        ),
                        status={
                            "pending": RefundStatus.CREATED,
                            "processed": RefundStatus.SUCCESSFUL,
                            "failed": RefundStatus.FAILED,
                        }[refund_data["status"]],
                        speed_requested=RefundSpeed.from_razorpay(
                            refund_data.get("speed_requested")
                        ),
                        speed_processed=RefundSpeed.from_razorpay(
                            refund_data.get("speed_processed")
                        ),
                        receipt=refund_data.get("receipt"),
                        notes=refund_data.get("notes") or {},
                        reason="Created from the Razorpay Dashboard",
                    )
                    refund_created.send_robust(
                        sender=Refund,
                        email=order.snapshot_email,
                        order_id=order.order_id,
                        razorpay_refund_id=razorpay_refund_id,
                    )
                except ValidationError as e:
                    logger.exception(
                        "Refund not saved due to validation error (razorpay_refund_id=%s, payment_id=%s)",
                        razorpay_refund_id,
                        payment_id,
                    )
                    RejectedRefund.objects.create(
                        razorpay_refund_id=razorpay_refund_id,
                        razorpay_payment_id=payment_id,
                        order=order,
                        reason="; ".join(e.messages),
                        raw_payload=payload_dict,
                    )

                    refund_not_saved.send_robust(
                        sender=RejectedRefund,
                        email=order.snapshot_email,
                        order_id=order.order_id,
                        razorpay_refund_id=razorpay_refund_id,
                    )

        return JsonResponse({"message": "Refund created"}, status=HTTPStatus.OK)

    def handle_refund_processed(self, payload_dict: dict) -> JsonResponse:
        """
        Handle the "refund.processed" event.

        Args:
            payload_dict (dict): The webhook payload received from Razorpay.

        Returns:
            JsonResponse: 200 OK on successful handling, or 404 Not Found if
            the refund does not exist.
        """
        razorpay_refund_id = payload_dict["payload"]["refund"]["entity"].get("id")
        logger.info(
            "Razorpay refund processed (razorpay_refund_id=%s)", razorpay_refund_id
        )

        with transaction.atomic():
            try:
                refund = (
                    Refund.objects.select_for_update()
                    .select_related("order")
                    .get(razorpay_refund_id=razorpay_refund_id)
                )
            except Refund.DoesNotExist:
                logger.warning(
                    "Refund not found (razorpay_refund_id=%s)", razorpay_refund_id
                )
                return JsonResponse(
                    {"error": "Refund not found"}, status=HTTPStatus.NOT_FOUND
                )

            if refund.status != RefundStatus.SUCCESSFUL:
                refund.status = RefundStatus.SUCCESSFUL
                refund.save()
                refund_successfully_processed.send_robust(
                    sender=Refund,
                    email=refund.order.snapshot_email,
                    order_id=refund.order.order_id,
                    razorpay_refund_id=razorpay_refund_id,
                )

            order = refund.order
            if order.status == OrderStatus.PAID:
                order.status = OrderStatus.REFUNDED
                order.save()

        return JsonResponse({"message": "Refund processed"}, status=HTTPStatus.OK)

    def handle_refund_failed(self, payload_dict: dict) -> JsonResponse:
        """
        Handle the "refund.failed" event.

        Args:
            payload_dict (dict): The webhook payload received from Razorpay.

        Returns:
            JsonResponse: 200 OK on successful handling, or 404 Not Found if
            the refund does not exist.
        """
        razorpay_refund_id = payload_dict["payload"]["refund"]["entity"].get("id")
        logger.info(
            "Razorpay refund failed (razorpay_refund_id=%s)", razorpay_refund_id
        )

        with transaction.atomic():
            try:
                refund = Refund.objects.select_for_update().get(
                    razorpay_refund_id=razorpay_refund_id
                )
            except Refund.DoesNotExist:
                logger.warning(
                    "Refund not found (razorpay_refund_id=%s)", razorpay_refund_id
                )
                return JsonResponse(
                    {"error": "Refund not found"}, status=HTTPStatus.NOT_FOUND
                )

            # never overwrite SUCCESSFUL or FAILED
            if refund.status == RefundStatus.CREATED:
                refund.status = RefundStatus.FAILED
                refund.save()
                refund_processing_failed.send_robust(
                    sender=Refund,
                    email=refund.order.snapshot_email,
                    order_id=refund.order.order_id,
                    razorpay_refund_id=razorpay_refund_id,
                )

        return JsonResponse({"message": "Refund failed"}, status=HTTPStatus.OK)

    def handle_refund_speed_changed(self, payload_dict: dict) -> JsonResponse:
        """
        Handle the "refund.speed_changed" event.

        Only speed_processed is updated.

        Args:
            payload_dict (dict): The webhook payload received from Razorpay.

        Returns:
            JsonResponse: 200 OK on successful handling, or 404 Not Found if
            the refund does not exist.
        """
        refund_data = payload_dict["payload"]["refund"]["entity"]
        razorpay_refund_id = refund_data.get("id")
        speed_processed = RefundSpeed.from_razorpay(refund_data.get("speed_processed"))
        logger.info(
            "Razorpay refund speed changed (razorpay_refund_id=%s)", razorpay_refund_id
        )

        with transaction.atomic():
            try:
                refund = Refund.objects.select_for_update().get(
                    razorpay_refund_id=razorpay_refund_id
                )
            except Refund.DoesNotExist:
                logger.warning(
                    "Refund not found (razorpay_refund_id=%s)", razorpay_refund_id
                )
                return JsonResponse(
                    {"error": "Refund not found"}, status=HTTPStatus.NOT_FOUND
                )

            if refund.speed_processed != speed_processed:
                Refund.objects.filter(pk=refund.pk).update(
                    speed_processed=speed_processed, updated_at=timezone.now()
                )
                refund_speed_changed.send_robust(
                    sender=Refund,
                    email=refund.order.snapshot_email,
                    order_id=refund.order.order_id,
                    razorpay_refund_id=razorpay_refund_id,
                )

        return JsonResponse({"message": "Refund speed changed"}, status=HTTPStatus.OK)
