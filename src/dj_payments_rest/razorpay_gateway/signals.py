"""
dj_payments_rest.razorpay_gateway.signals
=========================================

Signals for Razorpay order and payment events.
"""

from django.dispatch import Signal

order_created = Signal()
order_verified_successfully = Signal()
order_verification_failed = Signal()

refund_created = Signal()
refund_successfully_processed = Signal()
refund_processing_failed = Signal()
refund_not_saved = Signal()
refund_speed_changed = Signal()