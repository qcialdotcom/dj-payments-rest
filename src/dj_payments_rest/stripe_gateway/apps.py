"""
dj_payments_rest.stripe_gateway.apps
====================================

App configuration for the Stripe gateway.
"""

from django.apps import AppConfig


class StripeGatewayConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "dj_payments_rest.stripe_gateway"
    verbose_name = "Stripe Payment Gateway"

    def ready(self) -> None:
        from . import checks  # noqa: F401
