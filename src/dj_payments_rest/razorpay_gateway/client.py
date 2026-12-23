"""
dj_payments_rest.razorpay_gateway.client
========================================

Razorpay API client configuration.
"""

import razorpay

from ..configs import settings

client = razorpay.Client(
    auth=(
        settings.RAZORPAY.RAZORPAY_KEY_ID,
        settings.RAZORPAY.RAZORPAY_KEY_SECRET,
    )
)
