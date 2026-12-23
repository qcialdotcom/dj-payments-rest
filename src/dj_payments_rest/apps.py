"""
dj_payments_rest.apps
=====================

Application configuration for dj_payments_rest.
"""

from django.apps import AppConfig


class DjPaymentsRestConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "dj_payments_rest"
    verbose_name = "Django Payments REST"

    def ready(self) -> None:
        from . import checks  # noqa: F401
