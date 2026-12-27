"""
dj_payments_rest.razorpay_gateway.models
========================================

Models for the Razorpay gateway integration.
"""

import uuid

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import models

from ..utils.currency import format_minor_to_major
from ..validators import validate_currency_code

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


class RefundType(models.TextChoices):
    FULL = "f", "Full"
    PARTIAL = "p", "Partial"


class RefundStatus(models.TextChoices):
    CREATED = "c", "Created"
    SUCCESSFUL = "s", "Successful"
    FAILED = "f", "Failed"


class RefundSpeed(models.TextChoices):
    NORMAL = "n", "Normal (5-7 days)"
    OPTIMUM = "o", "Optimum (Instant but with extra charges)"

    @classmethod
    def from_razorpay(cls, value):
        """
        Convert a Razorpay speed to a RefundSpeed.

        Razorpay sends "normal" or "optimum" as the requested speed, and
        "normal" or "instant" as the processed speed.

        Raises:
            ValidationError: If the value is not recognized.
        """
        if value in ("optimum", "instant"):
            return cls.OPTIMUM
        if value == "normal":
            return cls.NORMAL
        raise ValidationError(f"Unknown Razorpay speed: {value}")


class Refund(models.Model):
    """
    A normal or instant refund issued against a paid order.

    Each order can have at most one refund, either full or partial.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    created_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        help_text="User who created the refund.",
    )
    created_by_email = models.EmailField(
        help_text="Email of the user who created the refund.",
    )

    order = models.OneToOneField(
        Order,
        on_delete=models.PROTECT,
        related_name="refund",
        help_text="Paid order being refunded. An order can be refunded only once.",
    )

    razorpay_refund_id = models.CharField(
        max_length=200,
        unique=True,
        help_text="Refund ID issued by Razorpay.",
    )

    amount_in_minor_unit = models.PositiveBigIntegerField(
        help_text=(
            "Refund amount in the smallest currency unit "
            "(e.g. INR 100.50 = 10050 paise, USD 100.50 = 10050 cents)."
        ),
    )

    currency = models.CharField(
        max_length=3,
        validators=[validate_currency_code],
        help_text="ISO 4217 currency code. Must match the order currency.",
    )

    refund_type = models.CharField(
        max_length=1,
        choices=RefundType.choices,
        default=RefundType.FULL,
        help_text="Type of refund: Full or Partial.",
    )

    status = models.CharField(
        max_length=1,
        choices=RefundStatus.choices,
        default=RefundStatus.CREATED,
        help_text="Current status of the refund.",
    )

    speed_requested = models.CharField(
        max_length=1,
        choices=RefundSpeed.choices,
        default=RefundSpeed.NORMAL,
        help_text="Speed of the refund.",
    )

    speed_processed = models.CharField(
        max_length=1,
        choices=RefundSpeed.choices,
        help_text="Speed Razorpay used. Defaults to the requested speed.",
    )

    receipt = models.CharField(
        max_length=200,
        null=True,
        blank=True,
        help_text="Optional receipt identifier sent with the refund request.",
    )

    notes = models.JSONField(
        default=dict,
        blank=True,
        help_text="Optional key-value pairs sent with the refund request.",
    )

    reason = models.TextField(help_text="Why the refund was issued.")

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-created_at",)
        permissions = (("can_manage_refund", "Can manage refund"),)

    def clean(self):
        super().clean()

        order = self.order

        if order.status != OrderStatus.PAID or not order.payment_id:
            raise ValidationError("Refund can only be issued for paid orders.")

        if self.refund_type == RefundType.FULL:
            if self.amount_in_minor_unit != order.amount_in_minor_unit:
                raise ValidationError(
                    "Full refund amount in smallest currency units must be equal to the order amount in smallest currency units."
                )
        elif not 0 < self.amount_in_minor_unit < order.amount_in_minor_unit:
            raise ValidationError(
                "Partial refund amount in smallest currency units must be between 0 and the order amount in smallest currency units."
            )

        if self.currency != order.currency:
            raise ValidationError("Refund currency must match the order currency.")

    def save(self, *args, **kwargs):
        if not self.speed_processed:
            self.speed_processed = self.speed_requested

        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"Refund {self.id} for Order {self.order.order_id}"


class RejectedRefund(models.Model):
    """
    Audit record of a refund.created webhook that the handler rejected
    because the Refund failed validation.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    razorpay_refund_id = models.CharField(
        max_length=200,
        blank=True,
        db_index=True,
        help_text="Refund ID sent by Razorpay, if any.",
    )
    razorpay_payment_id = models.CharField(
        max_length=200,
        blank=True,
        db_index=True,
        help_text="Payment ID the refund was reported against.",
    )
    order = models.ForeignKey(
        Order,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="rejected_refunds",
        help_text="Matched order, or null if no order matched the payment.",
    )
    reason = models.TextField(
        help_text="Why the refund was rejected.",
    )
    raw_payload = models.JSONField(
        default=dict,
        help_text="Full webhook payload exactly as received.",
    )
    created_at = models.DateTimeField(
        auto_now_add=True,
        db_index=True,
        help_text="When the rejection was recorded.",
    )

    class Meta:
        ordering = ("-created_at",)

    def __str__(self):
        return f"Rejected refund {self.razorpay_refund_id} at {self.created_at}"
