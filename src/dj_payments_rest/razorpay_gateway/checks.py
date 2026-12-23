"""
dj_payments_rest.razorpay_gateway.checks
========================================

Custom system checks for the Razorpay gateway integration.
"""

from typing import Any

from django.core.checks import CheckMessage, Error, register

from dj_payments_rest.configs import settings


@register("dj_payments_rest")
def check_razorpay_credentials(app_configs: Any, **kwargs: Any) -> list[CheckMessage]:
    razorpay_settings = settings.RAZORPAY

    missing = [
        name
        for name in ("RAZORPAY_KEY_ID", "RAZORPAY_KEY_SECRET")
        if not getattr(razorpay_settings, name, None)
    ]

    if missing:
        return [
            Error(
                f"Razorpay configuration is missing: {', '.join(missing)}.",
                hint="Configure the missing values inside DJ_PAYMENTS_REST['RAZORPAY'].",
                id="dj_payments_rest.razorpay_gateway.E001",
            )
        ]

    return []
