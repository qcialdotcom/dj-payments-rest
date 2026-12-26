"""
dj_payments_rest.razorpay_gateway.urls
======================================

URL patterns for Razorpay payment gateway integration.
"""

from django.urls import path

from ..configs import settings
from .views import InitiateRefundView, RetryRefundView
from .webhooks import RazorpayWebhookView

app_name = "razorpay_gateway"

urlpatterns = [
    path(
        f"{settings.RAZORPAY.WEBHOOK_URL_PREFIX}/webhook/",
        RazorpayWebhookView.as_view(),
        name="razorpay-webhook",
    ),
    path(
        "refunds/initiate/<str:payment_id>/",
        InitiateRefundView.as_view(),
        name="initiate_refund",
    ),
    path(
        "refunds/<uuid:pk>/retry/",
        RetryRefundView.as_view(),
        name="retry_refund",
    ),
]
