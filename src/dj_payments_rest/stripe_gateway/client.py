"""
dj_payments_rest.stripe_gateway.client
======================================

Stripe API client configuration.
"""

import logging

import stripe
from django.core.exceptions import ImproperlyConfigured

from ..configs import settings

logger = logging.getLogger(__name__)


def get_stripe_client() -> stripe.StripeClient:
    """
    Build a Stripe API client from the configured secret key.

    A new client is created on every call.

    Returns:
        stripe.StripeClient: A client authenticated with STRIPE_SECRET_KEY.

    Raises:
        ImproperlyConfigured: If the secret key is missing or empty.
    """
    secret_key: str | None = getattr(settings.STRIPE, "STRIPE_SECRET_KEY", None)

    if not secret_key:
        message = "Stripe configuration is missing: STRIPE_SECRET_KEY."
        logger.error(message)
        raise ImproperlyConfigured(message)

    return stripe.StripeClient(secret_key)
