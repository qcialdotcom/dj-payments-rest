"""
dj_payments_rest.checks
=======================

Django system checks for dj_payments_rest.
"""

import re
from typing import Any

from django.core.checks import CheckMessage, Error, register

from .configs import settings


@register("dj_payments_rest")
def check_currency_keys(app_configs: Any, **kwargs: Any) -> list[CheckMessage]:
    keys = {
        "code",
        "name",
        "symbol",
        "minor_unit",
        "subunit_per_unit",
        "decimal_places",
        "symbol_on_left",
        "gateway_minimum_allowed_amount_in_minor_unit",
    }
    errors = []

    for currency in settings.SETTINGS.ALLOWED_CURRENCIES:
        if not isinstance(currency, dict) or not keys <= currency.keys():
            errors.append(
                Error(
                    f"Currency must be a dict with all keys: {currency}",
                    hint=f"Each entry in ALLOWED_CURRENCIES must contain: {', '.join(sorted(keys))}.",
                    id="dj_payments_rest.E001",
                )
            )

    return errors


@register("dj_payments_rest")
def check_currency_code(app_configs: Any, **kwargs: Any) -> list[CheckMessage]:
    errors = []

    for currency in settings.SETTINGS.ALLOWED_CURRENCIES:
        if isinstance(currency, dict) and "code" in currency:
            code = currency["code"]
            if not isinstance(code, str) or not re.fullmatch(r"[A-Z]{3}", code):
                errors.append(
                    Error(
                        f"'code' must be 3 uppercase letters: {code!r}",
                        hint="ALLOWED_CURRENCIES must contain valid 3-letter uppercase ISO 4217 currency codes.",
                        id="dj_payments_rest.E002",
                    )
                )

    return errors


@register("dj_payments_rest")
def check_currency_name(app_configs: Any, **kwargs: Any) -> list[CheckMessage]:
    errors = []

    for currency in settings.SETTINGS.ALLOWED_CURRENCIES:
        if isinstance(currency, dict) and "name" in currency:
            name = currency["name"]
            if not isinstance(name, str):
                errors.append(
                    Error(
                        f"'name' must be a string: {name!r}",
                        hint="Set 'name' to the currency name, e.g. 'Indian Rupee'.",
                        id="dj_payments_rest.E003",
                    )
                )

    return errors


@register("dj_payments_rest")
def check_currency_symbol(app_configs: Any, **kwargs: Any) -> list[CheckMessage]:
    errors = []

    for currency in settings.SETTINGS.ALLOWED_CURRENCIES:
        if isinstance(currency, dict) and "symbol" in currency:
            symbol = currency["symbol"]
            if not isinstance(symbol, str):
                errors.append(
                    Error(
                        f"'symbol' must be a string: {symbol!r}",
                        hint="Set 'symbol' to the currency symbol, e.g. '₹' or '$'.",
                        id="dj_payments_rest.E004",
                    )
                )

    return errors


@register("dj_payments_rest")
def check_currency_minor_unit(app_configs: Any, **kwargs: Any) -> list[CheckMessage]:
    errors = []

    for currency in settings.SETTINGS.ALLOWED_CURRENCIES:
        if isinstance(currency, dict) and "minor_unit" in currency:
            minor_unit = currency["minor_unit"]
            if not isinstance(minor_unit, str):
                errors.append(
                    Error(
                        f"'minor_unit' must be a string: {minor_unit!r}",
                        hint="Set 'minor_unit' to the subunit name, e.g. 'PAISE' or 'CENT'.",
                        id="dj_payments_rest.E005",
                    )
                )

    return errors


@register("dj_payments_rest")
def check_currency_subunit(app_configs: Any, **kwargs: Any) -> list[CheckMessage]:
    errors = []

    for currency in settings.SETTINGS.ALLOWED_CURRENCIES:
        if isinstance(currency, dict) and "subunit_per_unit" in currency:
            subunit = currency["subunit_per_unit"]
            if type(subunit) is not int or subunit <= 0:
                errors.append(
                    Error(
                        f"'subunit_per_unit' must be a positive integer: {subunit!r}",
                        hint="Set 'subunit_per_unit' to the number of subunits in one unit, e.g. 100.",
                        id="dj_payments_rest.E006",
                    )
                )

    return errors


@register("dj_payments_rest")
def check_currency_decimal_places(
    app_configs: Any, **kwargs: Any
) -> list[CheckMessage]:
    errors = []

    for currency in settings.SETTINGS.ALLOWED_CURRENCIES:
        if isinstance(currency, dict) and "decimal_places" in currency:
            decimals = currency["decimal_places"]
            if type(decimals) is not int or decimals < 0:
                errors.append(
                    Error(
                        f"'decimal_places' must be 0 or a positive integer: {decimals!r}",
                        hint="Set 'decimal_places' to an integer such as 0, 2 or 3.",
                        id="dj_payments_rest.E007",
                    )
                )

    return errors


@register("dj_payments_rest")
def check_currency_symbol_on_left(
    app_configs: Any, **kwargs: Any
) -> list[CheckMessage]:
    errors = []

    for currency in settings.SETTINGS.ALLOWED_CURRENCIES:
        if isinstance(currency, dict) and "symbol_on_left" in currency:
            on_left = currency["symbol_on_left"]
            if not isinstance(on_left, bool):
                errors.append(
                    Error(
                        f"'symbol_on_left' must be True or False: {on_left!r}",
                        hint="Use True or False without quotes.",
                        id="dj_payments_rest.E008",
                    )
                )

    return errors

@register("dj_payments_rest")
def check_currency_gateway_minimum_amount(
    app_configs: Any, **kwargs: Any
) -> list[CheckMessage]:
    errors = []

    for currency in settings.SETTINGS.ALLOWED_CURRENCIES:
        if (
            isinstance(currency, dict)
            and "gateway_minimum_allowed_amount_in_minor_unit" in currency
        ):
            minimum = currency["gateway_minimum_allowed_amount_in_minor_unit"]
            if type(minimum) is not int or minimum <= 0:
                errors.append(
                    Error(
                        f"'gateway_minimum_allowed_amount_in_minor_unit' must be a positive integer: {minimum!r}",
                        hint="Set 'gateway_minimum_allowed_amount_in_minor_unit' to an integer greater than 0, e.g. 100.",
                        id="dj_payments_rest.E009",
                    )
                )

    return errors
