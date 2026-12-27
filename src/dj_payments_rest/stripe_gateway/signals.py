"""
dj_payments_rest.stripe_gateway.signals
=======================================

Signals for Stripe payment events.
"""

from django.dispatch import Signal

payment_intent_created = Signal()
payment_intent_updated = Signal()
payment_intent_successfully_processed = Signal()
payment_intent_processing_failed = Signal()
