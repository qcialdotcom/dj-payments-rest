"""
dj_payments_rest.stripe_gateway.checks
======================================

Custom system checks for the Stripe gateway integration.
"""

import re
from typing import Any

from django.conf import settings as django_settings
from django.core.checks import CheckMessage, Error, register

from dj_payments_rest.configs import settings


@register("dj_payments_rest")
def check_stripe_credentials(app_configs: Any, **kwargs: Any) -> list[CheckMessage]:
    stripe_settings = settings.STRIPE

    missing = [
        name
        for name in (
            "STRIPE_SECRET_KEY",
            "STRIPE_PUBLISHABLE_KEY",
            "STRIPE_WEBHOOK_SECRET",
        )
        if not getattr(stripe_settings, name, None)
    ]

    if missing:
        return [
            Error(
                f"Stripe configuration is missing: {', '.join(missing)}.",
                hint="Configure the missing values inside DJ_PAYMENTS_REST['STRIPE'].",
                id="dj_payments_rest.stripe_gateway.E001",
            )
        ]

    return []


@register("dj_payments_rest")
def check_stripe_webhook_url_prefix(
    app_configs: Any, **kwargs: Any
) -> list[CheckMessage]:
    if django_settings.DEBUG or getattr(django_settings, "TESTING", False):
        return []

    prefix = getattr(settings.STRIPE, "WEBHOOK_URL_PREFIX", None)

    if prefix == "random_string":
        return [
            Error(
                "WEBHOOK_URL_PREFIX must not use the default 'random_string' in production.",
                hint="Set a unique value in DJ_PAYMENTS_REST['STRIPE']['WEBHOOK_URL_PREFIX'].",
                id="dj_payments_rest.stripe_gateway.E002",
            )
        ]

    if not isinstance(prefix, str) or not re.fullmatch(r"[A-Za-z0-9_-]{10,}", prefix):
        return [
            Error(
                "WEBHOOK_URL_PREFIX must be at least 10 URL-safe characters.",
                hint="Use only letters, digits, '-' and '_'.",
                id="dj_payments_rest.stripe_gateway.E003",
            )
        ]

    return []


@register("dj_payments_rest")
def check_stripe_dashboard_actor_email(
    app_configs: Any, **kwargs: Any
) -> list[CheckMessage]:
    email = getattr(settings.STRIPE, "STRIPE_DASHBOARD_ACTOR_EMAIL", None)

    if not isinstance(email, str) or not re.fullmatch(
        r"[^@\s]+@[^@\s]+\.[^@\s]+", email
    ):
        return [
            Error(
                "STRIPE_DASHBOARD_ACTOR_EMAIL must be a valid email address.",
                hint="Set a valid email in DJ_PAYMENTS_REST['STRIPE']['STRIPE_DASHBOARD_ACTOR_EMAIL'].",
                id="dj_payments_rest.stripe_gateway.E004",
            )
        ]

    return []
