# SPDX-License-Identifier: MIT
"""Create the demo users ada, bob and carol, so a fresh clone can try the chat."""

from importlib import import_module

from django.conf import settings
from django.core.management import CommandError

from chat.models import User

base = import_module("..base", __package__)

NAMES = ("ada", "bob", "carol")
PASSWORD = "a-long-password"


@base.command()
@base.pass_logger
def main(logger):
    # The password is public, so these accounts must never reach a production database.
    if not settings.DEBUG:
        raise CommandError(
            "seed_demo creates users with a known password and runs only with DEBUG."
        )
    for name in NAMES:
        if User.objects.filter(username=name).exists():
            logger.info("User %s exists.", name)
            continue
        User.objects.create_user(name, password=PASSWORD)
        logger.info("Created user %s with the password %s.", name, PASSWORD)
