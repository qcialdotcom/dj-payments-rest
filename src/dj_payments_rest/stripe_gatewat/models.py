"""
dj_payments_rest.stripe_gateway.models
======================================

Models for the Stripe gateway.
"""

import uuid

from django.contrib.auth import get_user_model
from django.db import models

from ..utils.currency import format_minor_to_major
from ..validators import validate_currency_code

User = get_user_model()


class PaymentStatus(models.TextChoices):
    CREATED = "c", "Created"
    PAID = "p", "Paid"
    FAILED = "f", "Failed"
    REFUNDED = "r", "Refunded"


class Payment(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    user = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="payments",
    )
    snapshot_email = models.EmailField(
        max_length=254,
        help_text="Snapshot of the user's email at the time of transaction.",
    )

    amount_in_minor_unit = models.PositiveBigIntegerField(
        help_text="Payment amount in the smallest currency unit (e.g., paise for INR, cents for USD). Examples: INR 100.50 = 10050 (paise), USD 100.50 = 10050 (cents)."
    )
    currency = models.CharField(
        max_length=3,
        validators=[validate_currency_code],
        help_text="ISO 4217 currency code (e.g., INR, USD, EUR).",
    )

    payment_intent_id = models.CharField(
        max_length=255,
        unique=True,
        help_text="Unique identifier for the payment transaction.",
    )
    status = models.CharField(
        max_length=1,
        choices=PaymentStatus.choices,
        default=PaymentStatus.CREATED,
        help_text="Current status of the payment.",
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-created_at",)

    def save(self, *args, **kwargs):
        self.snapshot_email = self.snapshot_email.lower().strip()
        self.currency = self.currency.upper().strip()

        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        if self.user and hasattr(self.user, "email"):
            email = self.user.email
        else:
            email = self.snapshot_email
        amount = format_minor_to_major(self.amount_in_minor_unit, self.currency)
        return f"{self.payment_intent_id} - {email} ({amount})"
