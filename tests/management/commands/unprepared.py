# SPDX-License-Identifier: MIT
"""A plain django-click command, which never sets up the logger pass_logger needs."""

import djclick as click

from chat.management.base import pass_logger


@click.command()
@pass_logger
def main(logger):
    logger.info("unreachable")
