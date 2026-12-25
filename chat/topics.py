# SPDX-License-Identifier: MIT
"""Topic names of the chat.

`room:<slug>` names one of the fixed rooms, `dm:<low pk>:<high pk>` the conversation of two users.
"""

import re

from django.contrib.auth.base_user import AbstractBaseUser
from django.contrib.auth.models import AnonymousUser

ROOMS = ("lobby", "python", "django")

# Canonical ids only: a leading zero would give one conversation a second topic.
_DIRECT = re.compile(r"dm:([1-9][0-9]*):([1-9][0-9]*)")


def room(slug: str) -> str:
    return f"room:{slug}"


def direct(user: AbstractBaseUser, other: AbstractBaseUser) -> str:
    first, second = sorted((user.pk, other.pk))
    return f"dm:{first}:{second}"


def is_room(topic: str) -> bool:
    kind, _, slug = topic.partition(":")
    return kind == "room" and slug in ROOMS


def direct_members(topic: str) -> tuple[int, int] | None:
    """The two user ids of a direct topic in canonical form, else None."""

    match = _DIRECT.fullmatch(topic)
    if match is None:
        return None

    first, second = int(match[1]), int(match[2])
    return (first, second) if first < second else None


def may_read(user: AbstractBaseUser | AnonymousUser, topic: str) -> bool:
    """Rooms are open to every logged-in user, a direct topic to its two users."""

    if not user.is_authenticated:
        return False
    if is_room(topic):
        return True

    members = direct_members(topic)
    return members is not None and user.pk in members
