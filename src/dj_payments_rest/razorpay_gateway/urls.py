"""
dj_payments_rest.razorpay_gateway.urls
======================================

URL patterns for Razorpay payment gateway integration.
"""

from django.urls import path

from ..configs import settings
from .webhooks import RazorpayWebhookView

urlpatterns = [
    path(
        f"{settings.RAZORPAY.WEBHOOK_URL_PREFIX}/webhook/",
        RazorpayWebhookView.as_view(),
        name="razorpay-webhook",
    ),
]
