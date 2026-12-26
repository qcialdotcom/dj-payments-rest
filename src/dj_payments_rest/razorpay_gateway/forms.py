from django import forms
from django.utils.safestring import mark_safe

from ..configs import settings

SPEED_CHOICES = [
    ("normal", "Normal (5–7 working days)"),
    ("optimum", "Instant, if supported (extra fee, see docs)"),
]

SPEED_HELP_TEXT = mark_safe(
    "Instant refunds are charged by Razorpay. "
    '<a href="https://razorpay.com/docs/payments/refunds/instant" '
    'target="_blank" rel="noopener noreferrer">See charges in the docs</a>.'
)


def get_currency_choices():
    return [
        (currency["code"], f"{currency['name']} ({currency['code']})")
        for currency in settings.SETTINGS.ALLOWED_CURRENCIES
    ]


class InitiateRefundForm(forms.Form):
    amount_in_minor_unit = forms.IntegerField(min_value=1)
    currency = forms.ChoiceField(choices=[])
    speed = forms.ChoiceField(choices=SPEED_CHOICES, help_text=SPEED_HELP_TEXT)
    reason = forms.CharField(widget=forms.Textarea)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["currency"] = forms.ChoiceField(choices=get_currency_choices())


class RetryRefundForm(forms.Form):
    speed = forms.ChoiceField(choices=SPEED_CHOICES, help_text=SPEED_HELP_TEXT)
