"""
dj_payments_rest.razorpay_gateway.models.order
==============================================

Models for the Razorpay gateway integration.
"""

import uuid

from django.contrib.auth import get_user_model
from django.db import models

from ...utils.currency import format_minor_to_major
from ...validators import validate_currency_code

User = get_user_model()


class OrderStatus(models.TextChoices):
    CREATED = "c", "Created"
    PAID = "p", "Paid"
    FAILED = "f", "Failed"
    REFUNDED = "r", "Refunded"


class Order(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    user = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="orders",
    )
    snapshot_email = models.EmailField(
        max_length=254,
        help_text="Snapshot of the user's email at the time of transaction.",
    )

    order_id = models.CharField(max_length=200, unique=True)
    payment_id = models.CharField(max_length=200, null=True, blank=True, unique=True)
    signature = models.CharField(max_length=500, null=True, blank=True, unique=True)

    amount_in_minor_unit = models.PositiveBigIntegerField(
        help_text="Payment amount in the smallest currency unit (e.g., paise for INR, cents for USD). Examples: INR 100.50 = 10050 (paise), USD 100.50 = 10050 (cents)."
    )
    currency = models.CharField(
        max_length=3,
        validators=[validate_currency_code],
        help_text="ISO 4217 currency code (e.g., INR, USD, EUR).",
    )

    receipt = models.CharField(
        max_length=200,
        null=True,
        blank=True,
        help_text="Optional receipt identifier for the order.",
    )

    notes = models.JSONField(
        default=dict,
        blank=True,
        help_text="Optional key-value pairs for additional order information.",
    )

    status = models.CharField(
        max_length=1,
        choices=OrderStatus.choices,
        default=OrderStatus.CREATED,
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    extra_data = models.JSONField(
        default=dict,
        blank=True,
        help_text="Optional field to store any additional data related to the order.",
    )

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
        if self.user and hasattr(self.user, "email"):
            email = self.user.email
        else:
            email = self.snapshot_email
        amount = format_minor_to_major(self.amount_in_minor_unit, self.currency)
        return f"{self.payment_id} - {email} ({amount})"
