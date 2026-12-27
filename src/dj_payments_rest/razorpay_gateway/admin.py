"""
dj_payments_rest.razorpay_gateway.admin
=======================================

Admin interface for the Razorpay gateway integration.
"""

from django.contrib import admin
from django.core.exceptions import ImproperlyConfigured
from django.urls import reverse
from django.utils.html import format_html

from ..exceptions import InvalidPaymentDataError
from ..utils.currency import get_major_unit_amount_from_minor_unit
from .models import Order, OrderStatus, Refund, RefundStatus, RejectedRefund


class PaidWithoutSignatureFilter(admin.SimpleListFilter):
    title = "paid without signature"
    parameter_name = "paid_without_signature"

    def lookups(self, request, model_admin):
        return (("yes", "Yes"),)

    def queryset(self, request, queryset):
        if self.value() == "yes":
            return queryset.filter(status=OrderStatus.PAID, signature__isnull=True)
        return queryset


class ReadOnlyModelAdmin(admin.ModelAdmin):
    def get_readonly_fields(self, request, obj=None):
        return [field.name for field in self.model._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class MajorUnitAmountMixin:
    @admin.display(description="Amount", ordering="amount_in_minor_unit")
    def amount(self, obj):
        try:
            value = get_major_unit_amount_from_minor_unit(
                obj.amount_in_minor_unit, obj.currency
            )
        except (InvalidPaymentDataError, ImproperlyConfigured):
            return f"{obj.amount_in_minor_unit} (minor units) {obj.currency}"
        return f"{value} {obj.currency}"


@admin.register(Order)
class OrderAdmin(MajorUnitAmountMixin, ReadOnlyModelAdmin):
    list_display = (
        "order_id",
        "payment_id",
        "snapshot_email",
        "amount",
        "currency",
        "status",
        "created_at",
    )
    list_filter = ("status", "currency", "created_at", PaidWithoutSignatureFilter)
    search_fields = ("order_id", "payment_id", "snapshot_email", "receipt")
    ordering = ("-created_at",)
    date_hierarchy = "created_at"
    list_select_related = ("user",)
    list_per_page = 25

    def get_readonly_fields(self, request, obj=None):
        return [*super().get_readonly_fields(request, obj), "refund_button"]

    @admin.display(description="Refund")
    def refund_button(self, obj):
        if obj is None or obj.status != OrderStatus.PAID or not obj.payment_id:
            return "-"
        url = reverse(
            "razorpay_gateway:initiate_refund",
            kwargs={"payment_id": obj.payment_id},
        )
        return format_html('<a class="button" href="{}">Refund</a>', url)


@admin.register(Refund)
class RefundAdmin(MajorUnitAmountMixin, ReadOnlyModelAdmin):
    list_display = (
        "razorpay_refund_id",
        "order",
        "amount",
        "currency",
        "refund_type",
        "status",
        "speed_requested",
        "speed_processed",
        "created_by_email",
        "created_at",
    )
    list_filter = (
        "status",
        "refund_type",
        "currency",
        "speed_requested",
        "speed_processed",
        "created_at",
    )
    search_fields = (
        "id",
        "razorpay_refund_id",
        "order__order_id",
        "order__payment_id",
        "created_by_email",
        "reason",
    )
    ordering = ("-created_at",)
    date_hierarchy = "created_at"
    list_select_related = ("order", "created_by")
    list_per_page = 25

    def get_readonly_fields(self, request, obj=None):
        return [*super().get_readonly_fields(request, obj), "retry_button"]

    @admin.display(description="Retry")
    def retry_button(self, obj):
        if obj is None or obj.status != RefundStatus.FAILED:
            return "-"
        url = reverse(
            "razorpay_gateway:retry_refund",
            kwargs={"pk": obj.pk},
        )
        return format_html('<a class="button" href="{}">Retry</a>', url)


@admin.register(RejectedRefund)
class RejectedRefundAdmin(ReadOnlyModelAdmin):
    list_display = (
        "razorpay_refund_id",
        "razorpay_payment_id",
        "order",
        "reason",
        "created_at",
    )
    list_filter = ("created_at",)
    search_fields = ("razorpay_refund_id", "razorpay_payment_id", "reason")
    ordering = ("-created_at",)
    date_hierarchy = "created_at"
    list_select_related = ("order",)
    list_per_page = 25
