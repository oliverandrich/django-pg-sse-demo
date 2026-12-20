---
title: "The same chat, built with django-pg-sse"
draft: true
---

The [Django News newsletter](https://django-news.com/archive/issue-368-ai-policy-dep-psf-survey-2026/) recently linked to [A real-time chat in Django, without Channels](https://en.andros.dev/blog/877489ba/a-real-time-chat-in-django-without-channels/). In it, Andros builds a small chat on top of his package [django-asgi-realtime](https://github.com/tanrax/django-asgi-realtime), and the demo code lives in [django-asgi-realtime-demo-chat](https://github.com/tanrax/django-asgi-realtime-demo-chat). I read it with a lot of interest, because I've been working on [django-pg-sse](https://github.com/oliverandrich/django-pg-sse) for a while now. Both packages want the same thing: live updates in a Django project without pulling in Channels, Daphne and Redis.

_So how different can two answers to the same question be?_ I wanted to know that for myself, not guess it. So I took my [django-project-starter](https://github.com/oliverandrich/django-project-starter), generated a fresh project and built the same chat.

## What Andros built

The chat in his post is small but complete. You log in with a normal Django account. There are three fixed rooms – lobby, python and django – and you can open a private conversation with any other user. Each room and each private chat shows who is online. The server sets the sender's name, so nobody can pretend to be someone else, and a message is cut to 500 characters.

Under the hood, django-asgi-realtime opens one WebSocket per page at `/realtime/`. A `Topic` class with a URL-style pattern such as `chat:<slug:room>` decides who may subscribe and what happens with a message the client publishes. The pub/sub backend in the tutorial is a SQLite file, created on first use. The package ships its own `realtime.js` with reconnects, backoff with jitter, a ping and the replay of missed messages after a reconnect.

Setting it up is about as much work as with django-pg-sse: an app in `INSTALLED_APPS`, one URL, and one place that decides who may read a topic. The difference is the direction. The browser sends over the same WebSocket, and `receive()` handles the message without a view of its own.

## The same feature set

I kept the feature set as close as I could:

- login with a username and password
- the rooms lobby, python and django
- private chats between two users
- who is online, per room and per private chat
- the name comes from the account, never from the client
- at most 500 characters per message; his server cuts longer ones, mine refuses them with a form error

![The lobby as ada sees it: two messages from bob on the left, her own on the right, and both of them online.](screenshot.png)

I added one thing: the page shows the last messages when you open it. django-pg-sse stores every event in PostgreSQL anyway, and the messages live in a normal model, so the history costs a single query.

## Starting from the starter

The starter asks a few questions through Copier. I answered PostgreSQL, password login and live updates, and said no to background tasks and Docker to keep the comparison small. I said yes to daisyUI, because its `chat` and `chat-bubble` classes save a lot of markup.

```sh
uvx copier copy --trust \
  -d project_name=chat -d database=postgresql -d background_tasks=false \
  -d 'login=["password"]' -d docker=false -d live_updates=true -d daisy_ui=true \
  gh:oliverandrich/django-project-starter django-pg-sse-demo
cd django-pg-sse-demo
mise trust
mise run bootstrap
```

With live updates switched on, the project already has `django_pg_sse` in `INSTALLED_APPS`, the stream view at `/events/`, htmx 4 with its `hx-sse` extension and a `chat/events.py` with a `can_subscribe()` policy. It runs on granian, so it speaks ASGI from the start. Andros replaces the project's `asgi.py` with the one from his package and adds the `/realtime/` endpoint to `urls.py`; I didn't have to touch either.

The settings got one more app and two keys:

```python
INSTALLED_APPS = [
    # …
    "django_pg_sse",
    "django_pg_sse.presence",
]

PG_SSE = {
    # events.py decides who may read a topic.
    "CAN_SUBSCRIBE": "chat.events.can_subscribe",
    # A reconnecting stream replays missed events from this window, after which they are pruned.
    "RETENTION_HOURS": env.int("EVENTS_RETENTION_HOURS", default=24),
    # Presence tracks the logged-in readers of every room and direct conversation.
    "PRESENCE_TOPICS": ["room:", "dm:"],
}
```

Andros configures a `PUBSUB` backend instead, a SQLite file in his tutorial. django-pg-sse has no such setting, since PostgreSQL is the backend.

## Who may read a topic

In django-asgi-realtime, a `Topic` class answers this. Its `pattern`, such as `chat:<slug:room>`, matches the topic name, and its `authorize()` method decides. In django-pg-sse it's one function, `CAN_SUBSCRIBE`, which gets the request and the topic name. My topics are `room:<slug>` and `dm:<pk>:<pk>`, with the smaller primary key first. The names and the rule live in `chat/topics.py`:

```python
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
```

The check for the order matters more than it looks. Without it, `dm:9:3` and `dm:3:9` would be two topics for one conversation, each with its own messages and its own presence. Andros' pattern converters do the parsing for him; I wrote the regular expression myself.

The policy in `chat/events.py` adds my rule to the default, which opens `public:` topics to everyone and `user:<pk>` to that user:

```python
def can_subscribe(request: HttpRequest, topic: str) -> bool:
    return topics.may_read(request.user, topic) or default_can_subscribe(request, topic)
```

It runs when a stream opens. If you take access away later, `close_streams()` ends the open streams, and the browser reconnects through the check again.

## Opening a room

Andros' views render the page and pass the topic name to the template; the browser subscribes from JavaScript. Mine do the same, plus the history. The messages live in a plain `Message` model with topic, author, text and a timestamp, and a `ModelForm` on `text` validates the input. Both are in the [repository](https://github.com/oliverandrich/django-pg-sse-demo/tree/main/chat).

```python
HISTORY = 50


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
    # The newest messages, shown oldest first.
    newest = Message.objects.filter(topic=topic).select_related("author").order_by("-pk")
    context = {
        "title": title,
        "topic": topic,
        "history": list(reversed(newest[:HISTORY])),
        "rooms": topics.ROOMS,
        "users": User.objects.exclude(pk=request.user.pk).order_by("username").only("username"),
        "online": present(topic),
        "form": MessageForm(),
    }
    return render(request, "chat.html", context)
```

One thing happens outside the view. The view renders the history, and only then does htmx open the stream. With django-pg-sse 0.7.0, a message sent in between was lost. It wasn't in the history, and the stream only delivered what came after the connect. Since 0.8.0, the page passes the position it rendered at to the stream, and the first connect replays from there. In 0.9.0, `StreamPositionMiddleware` reads that position before the view runs. It takes one line in `MIDDLEWARE`:

```python
MIDDLEWARE = [
    # ...
    "django_pg_sse.middleware.StreamPositionMiddleware",
]
```

A message that commits between the middleware and the history query arrives in the history and again in the replay. Its id and the guard in the template show it only once.

## Sending a message

Here the two approaches differ the most. Andros' client calls `publish()` over the WebSocket, and `receive()` on the topic class broadcasts the message. With django-pg-sse the stream only goes one way, from server to browser. Sending a message is a normal htmx POST to a normal Django view:

```python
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
```

htmx 4 swaps error responses too, so every refusal answers with HTML the form can show, and an expired session sends the browser to the login page. `broadcast()` sends after the transaction commits, so a rollback sends nothing. Every open page of that topic receives the rendered HTML.

_Isn't a POST per message wasteful compared to a WebSocket frame?_ It is more work per message, no question. In return it's a plain Django view, with the CSRF check, the form, the middleware and the tests I already know. For a chat with a handful of people I don't mind that trade. For something chatty, like cursors in a collaborative editor, I'd think about it differently.

## The page

Andros' template holds a list and a script that subscribes, renders each message into an `<li>` and publishes from the form. Mine renders everything on the server, so the template is mostly partials that the views and the broadcasts reuse. Here are the parts that matter, without the sidebar and some markup:

```html+django
{% load pg_sse %}

{% partialdef online inline %}
  <p id="online" {% if oob %}hx-swap-oob="true"{% endif %}>
    {{ online|length }} online:
    {% for reader in online %}{{ reader.meta.name }}{% if not forloop.last %}, {% endif %}{% endfor %}
  </p>
{% endpartialdef online %}

<div id="messages">
  {% for message in history %}
    {% partialdef message inline %}
      <div id="message-{{ message.pk }}" class="chat chat-start" data-author="{{ message.author.username }}">
        <div class="chat-header text-xs">{{ message.author.username }} …</div>
        <div class="chat-bubble break-words">{{ message.text }}</div>
      </div>
    {% endpartialdef message %}
  {% endfor %}
</div>

{% partialdef form inline %}
  <form id="send" hx-post="{% url 'send' %}" hx-swap="outerHTML">
    <input type="hidden" name="topic" value="{{ topic }}">
    {{ form.text }}
    <button class="btn btn-primary">Send</button>
    {% for error in form.non_field_errors %}<p class="text-error">{{ error }}</p>{% endfor %}
    {% for error in form.text.errors %}<p class="text-error">{{ error }}</p>{% endfor %}
  </form>
{% endpartialdef form %}

{# One stream per page. Messages and the online list arrive as out-of-band swaps. #}
{# persistent: a hidden tab keeps its stream, so its reader stays online. #}
<div {% sse_attrs topic persistent=True %}></div>

{% partialdef broadcast %}
  {# The target matches nothing once the message is on the page, such as after a replay. #}
  <div hx-swap-oob='beforeend target:"#messages:not(:has(> #message-{{ message.pk }}))"'>{% partial message %}</div>
{% endpartialdef broadcast %}
```

`sse_attrs` writes the `hx-sse:connect` attribute with the topic and the signed render position. Everything that arrives on the stream is an out-of-band swap: a new message goes to the end of `#messages`, a new online list replaces `#online`. The guard in the target is why each message carries a stable id. htmx 4 appends with `beforeend` without comparing ids, so the target matches nothing once the message is on the page.

## Who is online

django-pg-sse has an optional presence app, which the settings above switch on for `room:` and `dm:` topics. The default identity is the logged-in user, so I needed no function of my own. A receiver for `presence_changed` renders the online list with the `online` partial and broadcasts it to the same topic:

```python
def render_online(online: list[Presence]) -> str:
    return render_to_string("chat.html#online", {"online": online, "oob": True})


async def show_who_is_here(sender: Any, topic: str, **kwargs: Any) -> None:
    # latest: a replay sends only the newest list, not each list the tab missed.
    await abroadcast_present(topic, render_online, latest="online")
```

`apps.py` connects it in `ready()`:

```python
presence_changed.connect(events.show_who_is_here, dispatch_uid="chat.show_who_is_here")
```

My first version read the list with `apresent()` and sent it with `abroadcast()`. With two workers that can go wrong: both read a list, and the older one can arrive last. The tab then shows someone who already left. django-pg-sse 0.8.0 adds `abroadcast_present()` for this. It waits half a second, reads the list then, and sends one list per worker for all changes in that time.

Andros sets `presence = True` on his topic class, and the browser receives a list of users with their `metas`, one per tab or device. His page renders it in JavaScript, mine renders the list on the server and swaps it in. His version gives client code more to work with, mine keeps the page free of rendering logic.

## A little JavaScript for the looks

The starter ships a strict Content Security Policy: no inline scripts, no `style` attributes. So the little JavaScript the chat has lives in `assets/js/chat.js`. The chat would work without it. It's there for the looks: your own messages sit on the right in your colour, as in most messengers.

```js
// Every reader of a topic receives the same HTML, so the page marks its own user's messages.
// The template keeps the list scrolled to the bottom with column-reverse.
(() => {
    const chat = document.getElementById("chat");
    if (!chat) return;
    const me = chat.dataset.me;
    const messages = document.getElementById("messages");

    const mark = (node) => {
        if (node.dataset?.author !== me) return;
        node.classList.replace("chat-start", "chat-end");
        node.querySelector(".chat-bubble")?.classList.add("chat-bubble-primary");
    };

    new MutationObserver((records) => {
        records.flatMap((record) => [...record.addedNodes]).forEach(mark);
    }).observe(messages, { childList: true });

    [...messages.children].forEach(mark);
})();
```

That's all of it. Andros' demo shows every message the same way, since his tutorial is about the library, not the design. Every reader of mine receives the same HTML, so the browser compares the author with the reader and moves your own messages to the right.

The list stays scrolled to the bottom without JavaScript. Its scroll container uses `flex-col-reverse`, so the browser anchors the scroll position at the bottom: a new message stays in view, and a reader who scrolled up keeps their place. My first version did this in about ten lines of JavaScript.

Everything else comes from htmx 4 and its `hx-sse` extension, which reconnects on its own. The replay after a reconnect comes from the server: django-pg-sse sends the events a browser missed, based on the last event id.

## Side by side

| | django-asgi-realtime | django-pg-sse |
|---|---|---|
| Transport | WebSocket, both ways | Server-sent events to the browser, POST back |
| Pub/sub | in-memory, SQLite, PostgreSQL or Redis | PostgreSQL `LISTEN`/`NOTIFY` |
| Needs | Python 3.12+, Django 6.1+ | Python 3.12+, Django 5.2+, PostgreSQL 15+ |
| Client | `realtime.js`, plain JavaScript | htmx 4 with `hx-sse`, or any SSE client |
| What travels | JSON | rendered HTML, or JSON with `broadcast_json()` |
| Replay after reconnect | yes | yes, from the stored events |
| Presence | built in, with metas per tab | optional app, one entry per reader |
| Message history on load | not in the tutorial | from the `Message` model |

Lines of code, counted with `wc -l`, comments and blank lines included. For his project I counted the chat files, for mine the lines I added to the generated project.

| | django-asgi-realtime demo | django-pg-sse chat |
|---|---|---|
| Python | 72 (`realtime.py` 27, `views.py` 33, `urls.py` 12) | 200 (`topics.py` 48, `views.py` +82, `forms.py` 20, `events.py` +23, `models.py` +15, rest +12) |
| Templates | 61 (`index.html` 56, `login.html` 5) | 104 (`chat.html`), login from the starter |
| JavaScript | inline in `index.html` | 21 (`chat.js`) |

Mine is more than twice as long. Part of that is the history, which needs a model, a migration and a form. Part of it is the starter's habits: docstrings, the daisyUI markup and a stricter check of the private topic names. And part of it is the POST: a view with validation and error output is simply more code than a `receive()` method.

## What I take from it

django-asgi-realtime is the lighter start. You don't need PostgreSQL, one connection carries both directions, and the JavaScript client already handles a lot of the hard parts. If your project runs on SQLite, or the browser sends a lot, that's a real advantage.

django-pg-sse fits the way I build projects. They run on PostgreSQL anyway, pages are rendered on the server, and htmx swaps the HTML. A message is a model, a view and a template partial, and the live part is one `broadcast()` call after the save. The cost is PostgreSQL as a hard requirement and a request for every message.

Building the chat turned up three things in django-pg-sse itself, and [0.8.0](https://github.com/oliverandrich/django-pg-sse/releases/tag/v0.8.0) fixes all of them. A message sent between the render and the connect now arrives. Online lists no longer arrive in the wrong order. And the stream view now refuses a WSGI server with an error, instead of starting a hub that never stops. [0.9.0](https://github.com/oliverandrich/django-pg-sse/releases/tag/v0.9.0) followed with the middleware above, and with `{% sse_scripts %}`, which retries a first connect that failed, such as during a deploy.

## The code

The chat lives in [oliverandrich/django-pg-sse-demo](https://github.com/oliverandrich/django-pg-sse-demo). It uses django-pg-sse 0.9.0. I generated it from django-project-starter.

Thanks to Andros for the tutorial. It made me look at my own library from the outside, and that's always useful. If you've built something with either of the two, I'd love to hear about it.
