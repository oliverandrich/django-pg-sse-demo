# SPDX-License-Identifier: MIT
"""Create the demo users ada, bob and carol, so a fresh clone can try the chat."""

from django.conf import settings
from django.core.management import CommandError

from chat.management.base import command, pass_logger
from chat.models import User

NAMES = ("ada", "bob", "carol")
PASSWORD = "a-long-password"


@command()
@pass_logger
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
