"""
dj_payments_rest.middleware
===========================

Middleware for the dj_payments_rest package.

Works with both plain Django views and Django REST framework views.
"""

from django.http import JsonResponse

from .exceptions import PaymentError


class PaymentErrorMiddleware:
    """Turn any PaymentError raised by a view into a JSON response."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_exception(self, request, exception):
        if isinstance(exception, PaymentError):
            return JsonResponse(
                {"detail": f"{exception.code}: {exception.message}"},
                status=exception.status_code,
            )
        return None
