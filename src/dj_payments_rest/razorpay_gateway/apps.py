"""
dj_payments_rest.razorpay_gateway.apps
======================================

App configuration for the Razorpay gateway.
"""

from django.apps import AppConfig


class RazorpayGatewayConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "dj_payments_rest.razorpay_gateway"
    verbose_name = "Razorpay Payment Gateway"

    def ready(self) -> None:
        from . import checks  # noqa: F401
