# SPDX-License-Identifier: MIT
from collections.abc import AsyncIterator, Iterable, Iterator
from typing import cast

from asgiref.sync import sync_to_async
from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.contrib.staticfiles.views import serve
from django.http import (
    Http404,
    HttpRequest,
    HttpResponse,
    HttpResponseBase,
    StreamingHttpResponse,
)
from django.shortcuts import get_object_or_404, redirect, render, resolve_url
from django.template.loader import render_to_string
from django.utils.cache import patch_cache_control
from django.views.decorators.http import require_POST
from django_htmx.http import HttpResponseClientRedirect
from django_pg_sse import broadcast, stream_position
from django_pg_sse.presence import present

from chat import topics
from chat.forms import MessageForm
from chat.models import Message, User

HISTORY = 50


def index(request: HttpRequest) -> HttpResponse:
    return redirect("room", "lobby")


@login_required
def room(request: HttpRequest, slug: str) -> HttpResponse:
    if slug not in topics.ROOMS:
        raise Http404
    return _chat(request, f"#{slug}", topics.room(slug))


@login_required
def direct(request: HttpRequest, username: str) -> HttpResponse:
    # login_required lets only logged-in users through.
    me = cast(User, request.user)
    other = get_object_or_404(User.objects.exclude(pk=me.pk), username=username)
    return _chat(request, f"@{other.username}", topics.direct(me, other))


def _chat(request: HttpRequest, title: str, topic: str) -> HttpResponse:
    # Read before the history: a message committed in between then arrives in the replay.
    # The guard in the broadcast's target skips one the history already shows.
    position = stream_position()
    # The newest messages, shown oldest first.
    newest = Message.objects.filter(topic=topic).select_related("author").order_by("-pk")
    context = {
        "title": title,
        "topic": topic,
        "position": position,
        "history": list(reversed(newest[:HISTORY])),
        "rooms": topics.ROOMS,
        "users": User.objects.exclude(pk=request.user.pk).order_by("username").only("username"),
        "online": present(topic),
        "form": MessageForm(),
    }
    return render(request, "chat.html", context)


@require_POST
def send(request: HttpRequest) -> HttpResponse:
    """Stores a message and pushes it to every open page of its topic."""
    topic = request.POST.get("topic", "")
    # htmx swaps error responses into the form, so each refusal answers with something to show.
    if not request.user.is_authenticated:
        return HttpResponseClientRedirect(resolve_url(settings.LOGIN_URL))
    form = MessageForm(request.POST)
    # The policy that guards reading the topic also guards writing to it.
    if not topics.may_read(request.user, topic):
        form.add_error(None, "You cannot write here.")
        return render(request, "chat.html#form", {"form": form, "topic": topic}, status=403)
    if not form.is_valid():
        return render(request, "chat.html#form", {"form": form, "topic": topic}, status=400)
    message = form.save(commit=False)
    message.topic = topic
    message.author = request.user
    message.save()
    broadcast(topic, render_to_string("chat.html#broadcast", {"message": message}))
    return render(request, "chat.html#form", {"form": MessageForm(), "topic": topic})


async def serve_static(request: HttpRequest, path: str) -> HttpResponseBase:
    """staticfiles' serve() for DEBUG, with a body Django's ASGI handler streams without a warning.

    serve() answers with a FileResponse over a synchronous file iterator, and the handler warns
    about every such response. file_serving.py serves STATIC_ROOT outside DEBUG.
    """
    response = await sync_to_async(serve)(request, path)
    # serve() sends Last-Modified without Cache-Control, so a browser may reuse a file
    # heuristically, such as tailwind.css after a rebuild. A 304 keeps revalidation cheap.
    # runserver answers /static/ in its own handler, so this applies under ASGI only.
    patch_cache_control(response, no_cache=True)
    if isinstance(response, StreamingHttpResponse):
        content = response.streaming_content
        if isinstance(content, Iterable):
            response.streaming_content = _read(iter(content))
    return response


async def _read(chunks: Iterator[bytes]) -> AsyncIterator[bytes]:
    # Each read runs in a thread; the file object stays on the response, which closes it.
    while (chunk := await sync_to_async(_next)(chunks)) is not None:
        yield chunk


def _next(chunks: Iterator[bytes]) -> bytes | None:
    return next(chunks, None)
