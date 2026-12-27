"""
dj_payments_rest.stripe_gateway.services.payments
=================================================

Payment service implementations for the Stripe gateway integration.
"""

import logging

import stripe
from django.db import transaction

from ...exceptions import (
    InvalidPaymentDataError,
    PaymentGatewayError,
    PaymentGatewayUnavailableError,
    PaymentRequestRejectedError,
)
from ...utils.currency import check_currency_and_amount_in_minor_unit
from ..client import get_stripe_client
from ..models import Payment, PaymentStatus
from ..signals import (
    payment_intent_created,
    payment_intent_successfully_processed,
    payment_intent_updated,
)

logger = logging.getLogger(__name__)


def create_intent(amount_in_minor_unit: int, currency: str) -> stripe.PaymentIntent:
    """
    Create a Stripe PaymentIntent.

    Args:
        amount_in_minor_unit (int): The amount in the smallest currency unit.
        currency (str): The 3-letter ISO 4217 currency code.

    Returns:
        stripe.PaymentIntent: The created PaymentIntent.

    Raises:
        InvalidPaymentDataError: If the currency or amount is invalid.
        ImproperlyConfigured: If the Stripe secret key is missing, or the currency config is missing its minimum amount.
        PaymentRequestRejectedError: If Stripe rejects the request.
        PaymentGatewayUnavailableError: If Stripe is unreachable, rate limited or has a server error.
        PaymentGatewayError: If Stripe returns any other error.
    """

    check_currency_and_amount_in_minor_unit(currency, amount_in_minor_unit)

    client = get_stripe_client()

    try:
        return client.v1.payment_intents.create(
            {
                "amount": amount_in_minor_unit,
                "currency": currency.lower(),
            }
        )

    except stripe.InvalidRequestError as e:
        logger.exception(
            "Stripe rejected intent creation (amount_in_minor_unit=%s, currency=%s)",
            amount_in_minor_unit,
            currency,
        )
        raise PaymentRequestRejectedError(
            "Stripe rejected the payment request. Please check the payment details."
        ) from e

    except (stripe.APIConnectionError, stripe.APIError, stripe.RateLimitError) as e:
        logger.exception(
            "Stripe unavailable during intent creation (amount_in_minor_unit=%s, currency=%s)",
            amount_in_minor_unit,
            currency,
        )
        raise PaymentGatewayUnavailableError(
            "Stripe is temporarily unavailable. Please try again later."
        ) from e

    except stripe.StripeError as e:
        logger.exception(
            "Stripe error during intent creation (amount_in_minor_unit=%s, currency=%s)",
            amount_in_minor_unit,
            currency,
        )
        raise PaymentGatewayError(
            "The payment gateway could not create the payment. Please try again."
        ) from e


def update_intent(
    intent_id: str, amount_in_minor_unit: int, currency: str
) -> stripe.PaymentIntent:
    """
    Update the amount and currency of a Stripe PaymentIntent.

    Args:
        intent_id (str): The PaymentIntent ID.
        amount_in_minor_unit (int): The new amount in the smallest currency unit.
        currency (str): The 3-letter ISO 4217 currency code.

    Returns:
        stripe.PaymentIntent: The updated PaymentIntent.

    Raises:
        InvalidPaymentDataError: If the currency or amount is invalid.
        ImproperlyConfigured: If the Stripe secret key is missing, or the currency config is missing its minimum amount.
        PaymentRequestRejectedError: If Stripe rejects the request.
        PaymentGatewayUnavailableError: If Stripe is unreachable, rate limited or has a server error.
        PaymentGatewayError: If Stripe returns any other error.
    """

    check_currency_and_amount_in_minor_unit(currency, amount_in_minor_unit)

    client = get_stripe_client()

    try:
        return client.v1.payment_intents.update(
            intent_id,
            {
                "amount": amount_in_minor_unit,
                "currency": currency.lower(),
            },
        )

    except stripe.InvalidRequestError as e:
        logger.exception("Stripe rejected intent update (intent_id=%s)", intent_id)
        raise PaymentRequestRejectedError(
            "Stripe rejected the payment update. Please check the payment details."
        ) from e

    except (stripe.APIConnectionError, stripe.APIError, stripe.RateLimitError) as e:
        logger.exception(
            "Stripe unavailable during intent update (intent_id=%s)", intent_id
        )
        raise PaymentGatewayUnavailableError(
            "Stripe is temporarily unavailable. Please try again later."
        ) from e

    except stripe.StripeError as e:
        logger.exception("Stripe error during intent update (intent_id=%s)", intent_id)
        raise PaymentGatewayError(
            "The payment gateway could not update the payment. Please try again."
        ) from e


def verify_payment(intent_id: str) -> bool:
    """
    Check with Stripe whether a PaymentIntent is paid.

    Ownership, amount and currency are not checked.

    Args:
        intent_id (str): The PaymentIntent ID.

    Returns:
        bool: True if the PaymentIntent status is "succeeded". False if it is
        not, or if the payment does not exist in the database.

    Raises:
        ImproperlyConfigured: If the Stripe secret key is missing.
        PaymentRequestRejectedError: If Stripe rejects the request.
        PaymentGatewayUnavailableError: If Stripe is unavailable.
        PaymentGatewayError: If Stripe returns any other error.
    """

    if not Payment.objects.filter(payment_intent_id=intent_id).exists():
        return False

    client = get_stripe_client()

    try:
        intent = client.v1.payment_intents.retrieve(intent_id)

    except stripe.InvalidRequestError as e:
        logger.exception(
            "Stripe rejected payment verification (intent_id=%s)", intent_id
        )
        raise PaymentRequestRejectedError(
            "Stripe could not verify this payment. Please check the payment details."
        ) from e

    except (stripe.APIConnectionError, stripe.APIError, stripe.RateLimitError) as e:
        logger.exception(
            "Stripe unavailable during verification (intent_id=%s)", intent_id
        )
        raise PaymentGatewayUnavailableError(
            "Stripe is temporarily unavailable and could not verify this payment. Please try again later."
        ) from e

    except stripe.StripeError as e:
        logger.exception("Stripe error during verification (intent_id=%s)", intent_id)
        raise PaymentGatewayError(
            "The payment gateway could not verify this payment. Please try again."
        ) from e

    return intent.status == "succeeded"


def create_payment(
    email: str, amount_in_minor_unit: int, currency: str
) -> stripe.PaymentIntent:
    """
    Create a Stripe PaymentIntent and save it in the database.

    Args:
        email (str): The payer's email.
        amount_in_minor_unit (int): The amount in the smallest currency unit.
        currency (str): The 3-letter ISO 4217 currency code.

    Returns:
        stripe.PaymentIntent: The created PaymentIntent.

    Raises:
        InvalidPaymentDataError: If the currency or amount is invalid.
        ImproperlyConfigured: If the Stripe secret key is missing, or the currency config is missing its minimum amount.
        PaymentRequestRejectedError: If Stripe rejects the request.
        PaymentGatewayUnavailableError: If Stripe is unreachable, rate limited or has a server error.
        PaymentGatewayError: If Stripe returns any other error.
        ValidationError: If the payment fails model validation when saved. The PaymentIntent has already been created at this point.
    """

    check_currency_and_amount_in_minor_unit(currency, amount_in_minor_unit)

    with transaction.atomic():
        intent = create_intent(amount_in_minor_unit, currency)

        Payment.objects.create(
            snapshot_email=email,
            payment_intent_id=intent.id,
            amount_in_minor_unit=amount_in_minor_unit,
            currency=currency.upper(),
        )

        logger.info(
            "Payment created successfully (intent_id=%s, email=%s)", intent.id, email
        )

    payment_intent_created.send_robust(sender=Payment, intent_id=intent.id, email=email)

    return intent


def update_payment(
    intent_id: str, amount_in_minor_unit: int, currency: str
) -> stripe.PaymentIntent:
    """
    Update the amount and currency of a payment on Stripe and in the database.

    Args:
        intent_id (str): The PaymentIntent ID.
        amount_in_minor_unit (int): The new amount in the smallest currency unit.
        currency (str): The 3-letter ISO 4217 currency code.

    Returns:
        stripe.PaymentIntent: The updated PaymentIntent.

    Raises:
        InvalidPaymentDataError: If the currency or amount is invalid.
        ImproperlyConfigured: If the Stripe secret key is missing, or the currency config is missing its minimum amount.
        PaymentRequestRejectedError: If Stripe rejects the request.
        PaymentGatewayUnavailableError: If Stripe is unreachable, rate limited or has a server error.
        PaymentGatewayError: If Stripe returns any other error.
    """

    check_currency_and_amount_in_minor_unit(currency, amount_in_minor_unit)

    with transaction.atomic():
        try:
            payment = Payment.objects.get(payment_intent_id=intent_id)
        except Payment.DoesNotExist as e:
            logger.warning("Payment not found for update (intent_id=%s)", intent_id)
            raise InvalidPaymentDataError("Payment not found.") from e

        if payment.status != PaymentStatus.CREATED:
            logger.warning("Payment can no longer be updated (intent_id=%s)", intent_id)
            raise InvalidPaymentDataError("This payment can no longer be updated.")

        intent = update_intent(intent_id, amount_in_minor_unit, currency)

        payment.amount_in_minor_unit = amount_in_minor_unit
        payment.currency = currency.upper()
        payment.save()
        logger.info(
            "Payment updated successfully (intent_id=%s, email=%s)",
            intent_id,
            payment.snapshot_email,
        )

    payment_intent_updated.send_robust(
        sender=Payment, intent_id=intent_id, email=payment.snapshot_email
    )

    return intent


def complete_payment(intent_id: str) -> bool:
    """
    Mark a payment as paid in the database if Stripe reports it as succeeded.

    Safe to call more than once for the same payment. Ownership is not checked.

    Args:
        intent_id (str): The PaymentIntent ID.

    Returns:
        bool: True if the payment is marked as paid. False if the PaymentIntent
        has not succeeded or the payment does not exist in the database.

    Raises:
        InvalidPaymentDataError: If the payment has been refunded or failed.
        ImproperlyConfigured: If the Stripe secret key is missing.
        PaymentRequestRejectedError: If Stripe rejects the request.
        PaymentGatewayUnavailableError: If Stripe is unreachable, rate limited or has a server error.
        PaymentGatewayError: If Stripe returns any other error.
    """

    verified = verify_payment(intent_id)

    if not verified:
        logger.warning("Payment not verified as succeeded (intent_id=%s)", intent_id)
        return False

    with transaction.atomic():
        try:
            payment = Payment.objects.select_for_update().get(
                payment_intent_id=intent_id
            )
        except Payment.DoesNotExist as e:
            logger.warning("Payment not found for completion (intent_id=%s)", intent_id)
            raise InvalidPaymentDataError("Payment not found.") from e

        if (
            payment.status == PaymentStatus.REFUNDED
            or payment.status == PaymentStatus.FAILED
        ):
            logger.warning(
                "Payment has been refunded or failed and cannot be marked as paid (intent_id=%s)",
                intent_id,
            )
            raise InvalidPaymentDataError(
                "This payment has been refunded or failed and cannot be marked as paid."
            )

        if payment.status == PaymentStatus.CREATED:
            payment.status = PaymentStatus.PAID
            payment.save()
            logger.info(
                "Payment marked as paid (intent_id=%s, email=%s)",
                intent_id,
                payment.snapshot_email,
            )

            payment_intent_successfully_processed.send_robust(
                sender=Payment, intent_id=intent_id, email=payment.snapshot_email
            )

            return True

        return payment.status == PaymentStatus.PAID
