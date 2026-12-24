"""
dj_payments_rest.management.commands.generate_webhook_secret
============================================================

Management command for generating a webhook secret for any payment provider.

Use: `uv run path/to/manage.py generate_webhook_secret`
"""

import secrets
from typing import Any

from django.core.management.base import BaseCommand


class Command(BaseCommand):
    """
    Generate a long, unpredictable webhook secret.
    """

    help = "Generate a secure random webhook secret."

    def handle(self, *args: Any, **options: Any) -> None:
        """
        Print a new webhook secret to stdout.

        The secret is built from 48 random bytes, giving 64 URL-safe characters.
        It is not saved anywhere.

        Args:
            *args (Any): Unused positional arguments.
            **options (Any): Unused command options.

        Returns:
            None
        """
        self.stdout.write(secrets.token_urlsafe(48))
