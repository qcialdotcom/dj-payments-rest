"""
dj_payments_rest.razorpay_gateway.client
========================================

Razorpay API client configuration.
"""

import logging

import razorpay
from django.core.exceptions import ImproperlyConfigured

from ..configs import settings

logger = logging.getLogger(__name__)


def get_razorpay_client() -> razorpay.Client:
    """
    Build a Razorpay API client from the configured credentials.

    A new client is created on every call.

    Returns:
        razorpay.Client: A client authenticated with RAZORPAY_KEY_ID and
        RAZORPAY_KEY_SECRET.

    Raises:
        ImproperlyConfigured: If either credential is missing or empty.
    """
    razorpay_settings = settings.RAZORPAY

    missing = [
        name
        for name in ("RAZORPAY_KEY_ID", "RAZORPAY_KEY_SECRET")
        if not getattr(razorpay_settings, name, None)
    ]

    if missing:
        message = f"Razorpay configuration is missing: {', '.join(missing)}."
        logger.error(message)
        raise ImproperlyConfigured(message)

    return razorpay.Client(
        auth=(
            razorpay_settings.RAZORPAY_KEY_ID,
            razorpay_settings.RAZORPAY_KEY_SECRET,
        )
    )
