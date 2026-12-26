"""
dj_payments_rest.razorpay_gateway.views
=======================================

Platform views for the Razorpay payment gateway integration.
"""

from typing import cast

from django.contrib import admin, messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.views.generic import FormView

from ..exceptions import (
    InvalidPaymentDataError,
    PaymentError,
    PaymentGatewayError,
    PaymentGatewayUnavailableError,
    PaymentRequestRejectedError,
)
from .forms import InitiateRefundForm, RetryRefundForm
from .models import Order, Refund
from .schemas.refund import RazorpayRefundRequestSchema
from .services.refund import initiate_refund, retry_initiate_refund

GATEWAY_ERRORS = (
    InvalidPaymentDataError,
    PaymentError,
    PaymentGatewayError,
    PaymentGatewayUnavailableError,
    PaymentRequestRejectedError,
)


class StaffAndRefundanagePermissionRequiredMixin(LoginRequiredMixin):
    """Mixin to ensure the user is a staff member with the 'can_manage_refund' permission."""

    def dispatch(self, request, *args, **kwargs):
        if not (
            request.user.is_active
            and request.user.is_staff
            and request.user.has_perm("razorpay_gateway.can_manage_refund")
        ):
            messages.error(request, "You do not have permission to access this page.")
            return redirect("admin:index")
        return super().dispatch(request, *args, **kwargs)


class InitiateRefundView(StaffAndRefundanagePermissionRequiredMixin, FormView):
    template_name = "razorpay_gateway/initiate_refund.html"
    form_class = InitiateRefundForm
    http_method_names = ["get", "post"]  # noqa: RUF012

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(admin.site.each_context(self.request))
        return context

    def form_valid(self, form):
        data = form.cleaned_data
        refund_request = RazorpayRefundRequestSchema(
            payment_id=self.kwargs["payment_id"],
            amount_in_minor_unit=data["amount_in_minor_unit"],
            currency=data["currency"],
            speed=data["speed"],
        )
        try:
            refund = initiate_refund(
                cast(User, self.request.user), refund_request, data["reason"]
            )
        except Order.DoesNotExist:
            messages.error(self.request, "No order exists for this payment.")
            return self.form_invalid(form)
        except ValidationError as e:
            form.add_error(None, e)
            return self.form_invalid(form)
        except GATEWAY_ERRORS as e:
            messages.error(self.request, str(e))
            return self.form_invalid(form)

        messages.success(self.request, "Refund created.")
        return redirect(
            reverse("admin:razorpay_gateway_refund_change", args=[refund.pk])
        )


class RetryRefundView(StaffAndRefundanagePermissionRequiredMixin, FormView):
    template_name = "razorpay_gateway/retry_refund.html"
    form_class = RetryRefundForm
    http_method_names = ["get", "post"]  # noqa: RUF012

    def get_refund(self):
        return get_object_or_404(Refund, pk=self.kwargs["pk"])

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["refund"] = self.get_refund()
        context.update(admin.site.each_context(self.request))
        return context

    def form_valid(self, form):
        refund = self.get_refund()
        try:
            refund = retry_initiate_refund(refund, form.cleaned_data["speed"])
        except ValidationError as e:
            form.add_error(None, e)
            return self.form_invalid(form)
        except GATEWAY_ERRORS as e:
            messages.error(self.request, str(e))
            return self.form_invalid(form)

        messages.success(self.request, "Refund retried.")
        return redirect(
            reverse("admin:razorpay_gateway_refund_change", args=[refund.pk])
        )
