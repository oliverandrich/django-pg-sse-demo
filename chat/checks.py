# SPDX-License-Identifier: MIT
"""System checks for settings a production process needs, all silent in DEBUG.

Without them the app starts and /health answers 200, yet pages or logins fail.
A missing SECRET_KEY answers every page with 500 and missing ALLOWED_HOSTS with 400.
Django's deploy checks report both only as warnings.
"""

from django.conf import settings
from django.core import checks
from django.core.exceptions import ImproperlyConfigured


def check_secret_key(app_configs, **kwargs) -> list[checks.CheckMessage]:
    if settings.DEBUG:
        return []

    try:
        # Django refuses to return an empty SECRET_KEY.
        if settings.SECRET_KEY:
            return []
    except ImproperlyConfigured:
        pass

    return [
        checks.Error(
            "SECRET_KEY is empty.",
            hint="Set the SECRET_KEY environment variable.",
            id="settings.E001",
        )
    ]


def check_allowed_hosts(app_configs, **kwargs) -> list[checks.CheckMessage]:
    if settings.DEBUG or settings.ALLOWED_HOSTS:
        return []

    return [
        checks.Error(
            "ALLOWED_HOSTS is empty.",
            hint="Set the ALLOWED_HOSTS environment variable to the site's host names.",
            id="settings.E002",
        )
    ]
