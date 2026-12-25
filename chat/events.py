# SPDX-License-Identifier: MIT
"""Who may read which server-sent event topic, and who is online. django-pg-sse runs the streams.

PG_SSE["CAN_SUBSCRIBE"] in settings.py points here. apps.py connects show_who_is_here().
"""

from typing import Any

from django.http import HttpRequest
from django.template.loader import render_to_string
from django_pg_sse.permissions import can_subscribe as default_can_subscribe
from django_pg_sse.presence import Presence, abroadcast_present

from chat import topics


def can_subscribe(request: HttpRequest, topic: str) -> bool:
    """Decides whether the requesting user may receive the events of `topic`.

    The default opens `public:` topics to everyone and `user:<pk>` to that user.
    Every other kind stays closed. Add a case for each kind of topic the project adds.
    It runs when a stream opens; call close_streams() after taking access away.
    """

    return topics.may_read(request.user, topic) or default_can_subscribe(request, topic)


def render_online(online: list[Presence]) -> str:
    return render_to_string("chat.html#online", {"online": online, "oob": True})


async def show_who_is_here(sender: Any, topic: str, **kwargs: Any) -> None:
    """Sends the online list of `topic` to its readers after a join or a leave.

    abroadcast_present() reads the list after a short delay.
    A wave of joins thus sends one list per worker, not one per join.
    """

    # latest: a replay sends only the newest list, not each list the tab missed.
    await abroadcast_present(topic, render_online, latest="online")
