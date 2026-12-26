"""
dj_payments_rest.razorpay_gateway.forms
=======================================

Forms for the Razorpay gateway integration.
"""


from django import forms

from ..configs import settings

SPEED_CHOICES = [("normal", "Normal"), ("optimum", "Instant")]


def get_currency_choices():
    return [
        (currency["code"], f"{currency['name']} ({currency['code']})")
        for currency in settings.SETTINGS.ALLOWED_CURRENCIES
    ]


class InitiateRefundForm(forms.Form):
    amount_in_minor_unit = forms.IntegerField(min_value=1)
    currency = forms.ChoiceField(choices=[])
    speed = forms.ChoiceField(choices=SPEED_CHOICES)
    reason = forms.CharField(widget=forms.Textarea)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["currency"] = forms.ChoiceField(choices=get_currency_choices())


class RetryRefundForm(forms.Form):
    speed = forms.ChoiceField(choices=SPEED_CHOICES)
