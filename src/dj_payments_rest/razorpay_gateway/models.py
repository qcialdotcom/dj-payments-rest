"""
dj_payments_rest.razorpay_gateway.models
========================================

Models for the Razorpay gateway integration.
"""

import uuid

from django.contrib.auth import get_user_model
from django.db import models

from ..utils.currency import format_minor_to_major
from ..validators import validate_currency_code

User = get_user_model()


class TransactionStatus(models.TextChoices):
    CREATED = "c", "Created"
    PAID = "p", "Paid"
    FAILED = "f", "Failed"
    REFUNDED = "r", "Refunded"


class Transaction(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    user = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="transactions",
    )
    snapshot_email = models.EmailField(
        max_length=254,
        help_text="Snapshot of the user's email at the time of transaction.",
    )

    order_id = models.CharField(max_length=200, unique=True)
    payment_id = models.CharField(max_length=200, null=True, blank=True, unique=True)
    signature = models.CharField(max_length=500, null=True, blank=True, unique=True)

    amount_in_minor_units = models.PositiveBigIntegerField(
        help_text="Payment amount in the smallest currency unit (e.g., paise for INR, cents for USD). Examples: INR 100.50 = 10050 (paise), USD 100.50 = 10050 (cents)."
    )
    currency = models.CharField(
        max_length=3,
        validators=[validate_currency_code],
        help_text="ISO 4217 currency code (e.g., INR, USD, EUR).",
    )

    status = models.CharField(
        max_length=1,
        choices=TransactionStatus.choices,
        default=TransactionStatus.CREATED,
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-created_at",)

    def save(self, *args, **kwargs):
        self.snapshot_email = self.snapshot_email.lower().strip()
        self.currency = self.currency.upper().strip()
        self.payment_id = self.payment_id or None
        self.signature = self.signature or None

        self.full_clean()

        super().save(*args, **kwargs)

    def __str__(self):
        email = self.user.email if self.user else self.snapshot_email
        amount = format_minor_to_major(self.amount_in_minor_units, self.currency)
        return f"{self.payment_id} - {email} ({amount})"
