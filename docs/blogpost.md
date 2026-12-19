---
title: "The same chat, built with django-pg-sse"
draft: true
---

Andros wrote a nice tutorial about a real-time chat in Django without Channels. I maintain a library that solves the same problem in a different way, so I rebuilt his chat with it. This is what that looked like, and where each approach has its strengths.

The Django News newsletter recently linked to [A real-time chat in Django, without Channels](https://en.andros.dev/blog/877489ba/a-real-time-chat-in-django-without-channels/). In it, Andros builds a small chat on top of his package [django-asgi-realtime](https://github.com/tanrax/django-asgi-realtime), and the demo code lives in [django-asgi-realtime-demo-chat](https://github.com/tanrax/django-asgi-realtime-demo-chat). I read it with a lot of interest, because I've been working on [django-pg-sse](https://github.com/oliverandrich/django-pg-sse) for a while now. Both packages want the same thing: live updates in a Django project without pulling in Channels, Daphne and Redis.

_So how different can two answers to the same question be?_ I wanted to know that for myself, not guess it. So I took my [django-project-starter](https://github.com/oliverandrich/django-project-starter), generated a fresh project and built the same chat.

## What Andros built

The chat in his post is small but complete. You log in with a normal Django account. There are three fixed rooms – lobby, python and django – and you can open a private conversation with any other user. Each room and each private chat shows who is online. The server sets the sender's name, so nobody can pretend to be someone else, and a message is cut to 500 characters.

Under the hood, django-asgi-realtime opens one WebSocket per page at `/realtime/`. A `Topic` class with a URL-style pattern such as `chat:<slug:room>` decides who may subscribe and what happens with a message the client publishes. The pub/sub backend in the tutorial is a SQLite file, created on first use. The package ships its own `realtime.js` with reconnects, backoff with jitter, a ping and the replay of missed messages after a reconnect.

I like how little ceremony that needs. One endpoint, one class per kind of topic, and the browser talks back over the same connection.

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

The starter asks a few questions through Copier. I answered PostgreSQL, password login and live updates, and said no to background tasks and Docker to keep the comparison small.

```sh
uvx copier copy --trust \
  -d project_name=chat -d database=postgresql -d background_tasks=false \
  -d 'login=["password"]' -d docker=false -d live_updates=true -d daisy_ui=true \
  gh:oliverandrich/django-project-starter django-pg-sse-chat
cd django-pg-sse-chat
mise trust
mise run bootstrap
```

I also said yes to daisyUI, because its `chat` and `chat-bubble` classes save a lot of markup.

With live updates switched on, the project already has `django_pg_sse` in `INSTALLED_APPS`, the stream view at `/events/` and a `chat/events.py` with a `can_subscribe()` policy that only opens `public:` and `user:<pk>` topics. Everything else is the chat itself.

## Who may read a topic

In django-asgi-realtime, the `authorize()` method of a topic class answers this. In django-pg-sse it's one function, `CAN_SUBSCRIBE`, which gets the request and the topic name. My topics are `room:<slug>` and `dm:<pk>:<pk>`, with the smaller primary key first.

```python
# chat/events.py
def can_subscribe(request: HttpRequest, topic: str) -> bool:
    if topic.startswith(("room:", "dm:")):
        return topics.may_read(request.user, topic)
    return default_can_subscribe(request, topic)
```

`may_read()` lives in a small module `chat/topics.py`:

```python
ROOMS = ("lobby", "python", "django")
_DIRECT = re.compile(r"dm:([1-9][0-9]*):([1-9][0-9]*)")


def may_read(user, topic: str) -> bool:
    """Rooms are open to every logged-in user, a direct topic to its two users."""
    if not user.is_authenticated:
        return False
    if is_room(topic):
        return True
    members = direct_members(topic)  # (first, second) only if first < second
    return members is not None and user.pk in members
```

The check for the order matters more than it looks. Without it, `dm:9:3` and `dm:3:9` would be two topics for one conversation, each with its own messages and its own presence.

It runs when a stream opens. If you take access away later, `close_streams()` ends the open streams, and the browser reconnects through the check again.

## Sending a message

Here the two approaches differ the most. Andros' client publishes over the WebSocket, and `receive()` on the topic class broadcasts the message. With django-pg-sse the stream only goes one way, from server to browser. Sending a message is a normal htmx POST to a normal Django view.

```python
@require_POST
def send(request: HttpRequest) -> HttpResponse:
    topic = request.POST.get("topic", "")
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

The view checks the topic with the same rule as `can_subscribe()`, validates the form, saves the message and calls `broadcast()` with the rendered HTML. Every refusal answers with something htmx can show. htmx 4 swaps error responses too, and my first version answered an expired session with an empty 403. That swapped the input field away. A code review caught it, and now the browser goes to the login page instead. `broadcast()` sends after the transaction commits, so a rollback sends nothing. Every open page of that topic receives the HTML, and htmx swaps it into the list of messages.

```html+django
{% partialdef message inline %}
  <div id="message-{{ message.pk }}" class="chat chat-start" data-author="{{ message.author.username }}">
    <div class="chat-header text-xs">{{ message.author.username }} …</div>
    <div class="chat-bubble break-words">{{ message.text }}</div>
  </div>
{% endpartialdef message %}

{% partialdef broadcast %}
  <div hx-swap-oob='beforeend target:"#messages:not(:has(> #message-{{ message.pk }}))"'>{% partial message %}</div>
{% endpartialdef broadcast %}
```

The page renders its history with the same `message` partial. The guard in the target skips a message that is already on the page, such as one that arrives again in a replay. The stream itself is one line:

```html+django
<div {% sse_attrs topic persistent=True since=position %}></div>
```

`since` covers the time between the render and the connect. The view renders the history, and only then does htmx open the stream. With django-pg-sse 0.7.0, a message sent in between was lost. It wasn't in the history, and the stream only delivered what came after the connect. Since 0.8.0, `sse_attrs` puts the position the page rendered at into the stream URL, and the first connect replays from there. The view reads that position before it queries the history:

```python
position = stream_position()
newest = Message.objects.filter(topic=topic).select_related("author").order_by("-pk")
```

A message that commits between the two then arrives twice, in the history and in the replay. The guard above skips the second one.

_Isn't a POST per message wasteful compared to a WebSocket frame?_ It is more work per message, no question. In return it's a plain Django view, with the CSRF check, the form, the middleware and the tests I already know. For a chat with a handful of people I don't mind that trade. For something chatty, like cursors in a collaborative editor, I'd think about it differently.

## Who is online

django-pg-sse has an optional presence app. I added `django_pg_sse.presence` to `INSTALLED_APPS` and told it which topics to track:

```python
PG_SSE = {
    "CAN_SUBSCRIBE": "chat.events.can_subscribe",
    "RETENTION_HOURS": env.int("EVENTS_RETENTION_HOURS", default=24),
    "PRESENCE_TOPICS": ["room:", "dm:"],
}
```

The default identity is the logged-in user, so I needed no function of my own. A receiver for `presence_changed` renders the online list and broadcasts it to the same topic. My first version read the list with `apresent()` and sent it with `abroadcast()`. With two workers that can go wrong: both read a list, and the older one can arrive last. The tab then shows someone who already left. django-pg-sse 0.8.0 adds `abroadcast_present()` for this. It waits half a second, reads the list then, and sends one list per worker for all changes in that time:

```python
def render_online(online: list[Presence]) -> str:
    return render_to_string("chat.html#online", {"online": online, "oob": True})


async def show_who_is_here(sender, topic: str, **kwargs) -> None:
    # latest: a replay sends only the newest list, not each list the tab missed.
    await abroadcast_present(topic, render_online, latest="online")
```

`apps.py` connects it to `presence_changed`.

django-asgi-realtime gives the browser a list of users with their `metas`, one per tab or device, and the page renders it in JavaScript. Mine renders the list on the server and swaps it in. Both work. His version gives client code more to work with, mine keeps the page free of rendering logic.

## The JavaScript I still needed

The starter ships a strict Content Security Policy: no inline scripts, no `style` attributes. So the little JavaScript the chat needs lives in a file under `assets/js/`. It marks your own messages, since every reader receives the same HTML, and it keeps the list scrolled to the bottom.

```js
const mark = (node) => {
    if (node.dataset?.author !== me) return false;
    node.classList.replace("chat-start", "chat-end");
    node.querySelector(".chat-bubble")?.classList.add("chat-bubble-primary");
    return true;
};

new MutationObserver((records) => {
    const added = records.flatMap((record) => [...record.addedNodes]);
    const mine = added.filter(mark);
    if (following || mine.length) scroller.scrollTop = scroller.scrollHeight;
}).observe(messages, { childList: true });
```

That's most of its 31 lines. Andros' page renders messages in JavaScript, so it can compare the name while it renders. Mine receives finished HTML, so it fixes the alignment afterwards.

Everything else comes from htmx 4 and its `hx-sse` extension, which reconnects on its own. The replay after a reconnect comes from the server: django-pg-sse sends the events a browser missed, based on the last event id.

## Testing it for real

A unit test can't tell you that a message shows up in another browser. The starter's browser tests run on Django's live server, which speaks WSGI and cannot stream. So I added a test that starts granian on the test database and lets two Chromium contexts chat with each other.

```python
def test_a_room_message_reaches_the_other_user(self):
    self.log_in(self.ada, "ada")
    self.log_in(self.bob, "bob")
    for page in (self.ada, self.bob):
        expect(page.locator("#online")).to_contain_text("2 online")
    self.send(self.ada, "Hello from ada")
    on_bob = self.bob.locator("#messages .chat", has_text="Hello from ada")
    expect(on_bob).to_have_class("chat chat-start")
    on_ada = self.ada.locator("#messages .chat", has_text="Hello from ada")
    expect(on_ada).to_have_class("chat chat-end")
```

Four tests cover a room message, a private message that a third user in the lobby never sees, the history after a reload and an expired session. They pass in a few seconds. To be sure they test the stream and not something else, I commented out the `broadcast()` call once. The three tests that wait for a message failed.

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
| Templates | 61 (`index.html` 56, `login.html` 5) | 100 (`chat.html`), login from the starter |
| JavaScript | inline in `index.html` | 31 (`chat.js`) |

Mine is more than twice as long. Part of that is the history, which needs a model, a migration and a form. Part of it is the starter's habits: docstrings, the daisyUI markup and a stricter check of the private topic names. And part of it is the POST: a view with validation and error output is simply more code than a `receive()` method.

## What I take from it

django-asgi-realtime is the lighter start. You don't need PostgreSQL, one connection carries both directions, and the JavaScript client already handles a lot of the hard parts. If your project runs on SQLite, or the browser sends a lot, that's a real advantage.

django-pg-sse fits the way I build projects. They run on PostgreSQL anyway, pages are rendered on the server, and htmx swaps the HTML. A message is a model, a view and a template partial, and the live part is one `broadcast()` call after the save. The cost is PostgreSQL as a hard requirement and a request for every message.

Two things surprised me while building. The first: after login, the starter's browser test landed on the chat page, which opened a stream against the WSGI live server. That started a django-pg-sse hub inside the test process, and its connections kept the test database from being dropped. The suite didn't fail, it hung. Fixing that also showed that ten of the starter's tests needed its default page at `/`. Both fixes went into django-project-starter 0.13.0: browser tests on the live server block `/events/`, and the tests of the page infrastructure bring their own URLconf. The chat test against granian keeps its streams.

The second was smaller. I ran `manage.py serve` instead of `mise run debugserver`, so Tailwind didn't rebuild, and the browser kept an old `tailwind.css` from its cache. All tests were green and the chat bubbles had no background. Looking at computed values in a real browser found that, the tests didn't.

Building the chat also turned up three things in django-pg-sse itself, and 0.8.0 fixes all of them. A message sent between the render and the connect now arrives. Online lists no longer arrive in the wrong order. And the stream view now refuses a WSGI server with an error, instead of starting a hub that never stops. That hub was the cause of the hanging test suite.

## Where things stand

The chat lives in [oliverandrich/django-pg-sse-chat](https://github.com/oliverandrich/django-pg-sse-chat). It uses django-pg-sse 0.8.0. I generated it from django-project-starter 0.11.0 and moved it to 0.13.0 with `copier update`.

Thanks to Andros for the tutorial. It made me look at my own library from the outside, and that's always useful. If you've built something with either of the two, I'd love to hear about it.
