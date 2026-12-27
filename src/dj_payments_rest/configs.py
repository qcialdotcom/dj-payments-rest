"""
dj_payments_rest.configs
========================

Configuration settings for the dj_payments_rest app.
"""

import copy
from typing import Any

from django.conf import settings as django_settings
from django.test.signals import setting_changed
from django.utils.functional import LazyObject
from django.utils.module_loading import import_string

DJ_AUTH_REST_SETTINGS_NAMESPACE = "DJ_PAYMENTS_REST"


class ObjDict(dict):
    """Dict with attribute access. Nested dicts are converted on access."""

    def __getattr__(self, item: str) -> Any:
        try:
            val = self[item]
        except KeyError:
            raise AttributeError(item) from None

        if isinstance(val, dict) and not isinstance(val, ObjDict):
            val = self[item] = ObjDict(val)

        return val


class ImportDict(ObjDict):
    """ObjDict that imports dotted-path strings on access."""

    def __getattr__(self, item: str) -> Any:
        val = super().__getattr__(item)

        if isinstance(val, str):
            val = self[item] = import_string(val)

        return val


default_settings: dict[str, ObjDict] = {
    "SETTINGS": ObjDict(
        {
            "ALLOWED_CURRENCIES": [
                {
                    "code": "USD",
                    "name": "United States Dollar",
                    "symbol": "$",
                    "minor_unit": "CENT",
                    "subunit_per_unit": 100,
                    "decimal_places": 2,
                    "symbol_on_left": True,
                    "gateway_minimum_allowed_amount_in_minor_unit": 1,
                },
                {
                    "code": "INR",
                    "name": "Indian Rupee",
                    "symbol": "₹",
                    "minor_unit": "PAISE",
                    "subunit_per_unit": 100,
                    "decimal_places": 2,
                    "symbol_on_left": True,
                    "gateway_minimum_allowed_amount_in_minor_unit": 100,
                },
            ],
        }
    ),
    "RAZORPAY": ObjDict(
        {
            "RAZORPAY_KEY_ID": None,
            "RAZORPAY_KEY_SECRET": None,
            "RAZORPAY_WEBHOOK_SECRET": None,
            "WEBHOOK_URL_PREFIX": "random_string",
            "RAZORPAY_DASHBOARD_ACTOR_EMAIL": "dashboard@razorpay.com",
        }
    ),
    "STRIPE": ObjDict(
        {
            "STRIPE_SECRET_KEY": None,
            "STRIPE_PUBLISHABLE_KEY": None,
            "STRIPE_WEBHOOK_SECRET": None,
            "WEBHOOK_URL_PREFIX": "random_string",
            "STRIPE_DASHBOARD_ACTOR_EMAIL": "dashboard@stripe.com",
        }
    ),
}


def deep_merge(base: dict, override: dict) -> ObjDict:
    """Recursively merge override into a copy of base, keeping base's dict type."""
    merged = type(base)(base) if isinstance(base, ObjDict) else ObjDict(base)

    for key, value in override.items():
        current = merged.get(key)

        if isinstance(value, dict) and isinstance(current, dict):
            merged[key] = deep_merge(current, value)
        elif isinstance(value, dict):
            merged[key] = ObjDict(value)
        else:
            merged[key] = value

    return merged


class Settings:
    def __init__(
        self,
        default_settings: dict[str, ObjDict],
        explicit_overriden_settings: dict | None = None,
    ) -> None:
        overriden_settings = (
            getattr(django_settings, DJ_AUTH_REST_SETTINGS_NAMESPACE, {})
            or explicit_overriden_settings
            or {}
        )

        self._load_default_settings(default_settings)
        self._override_settings(overriden_settings)

    def _load_default_settings(self, default_settings: dict[str, ObjDict]) -> None:
        for setting_name, setting_value in copy.deepcopy(default_settings).items():
            if setting_name.isupper():
                setattr(self, setting_name, setting_value)

    def _override_settings(self, overriden_settings: dict) -> None:
        for setting_name, setting_value in overriden_settings.items():
            if isinstance(setting_value, dict):
                base = getattr(self, setting_name, None)
                setting_value = (
                    deep_merge(base, setting_value)
                    if isinstance(base, dict)
                    else ObjDict(setting_value)
                )

            setattr(self, setting_name, setting_value)


class LazySettings(LazyObject):
    def _setup(self, explicit_overriden_settings: dict | None = None) -> None:
        self._wrapped = Settings(default_settings, explicit_overriden_settings)


settings = LazySettings()


def reload_dj_auth_rest_settings(*args, **kwargs) -> None:
    setting, value = kwargs["setting"], kwargs["value"]

    if setting == DJ_AUTH_REST_SETTINGS_NAMESPACE:
        settings._setup(explicit_overriden_settings=value)


setting_changed.connect(reload_dj_auth_rest_settings)
