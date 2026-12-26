"""
dj_payments_rest_project.urls
=============================

Root URL configuration for dj_payments_rest_project.
"""

from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path('admin/', admin.site.urls),
    path("razorpay/", include("dj_payments_rest.razorpay_gateway.urls")),
]
