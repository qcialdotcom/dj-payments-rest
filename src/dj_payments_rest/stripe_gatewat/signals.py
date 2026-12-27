"""
dj_payments_rest.stripe_gateway.signals
=======================================

Signals for Stripe payment events.
"""

from django.dispatch import Signal

payment_created = Signal()
payment_successfully_processed = Signal()
payment_processing_failed = Signal()