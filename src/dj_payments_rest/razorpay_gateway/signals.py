"""
dj_payments_rest.razorpay_gateway.signals
=========================================

Signals for Razorpay order and payment events.
"""

from django.dispatch import Signal

order_created = Signal()
order_verified_successfully = Signal()
order_verification_failed = Signal()
