# django-pg-sse chat

A real-time chat that shows [django-pg-sse](https://github.com/oliverandrich/django-pg-sse) in a Django project.
It has three rooms, direct messages between users, and a list of who is online.
Messages reach every open browser over PostgreSQL LISTEN/NOTIFY and server-sent events.
No Redis and no WebSocket server are involved.

![The lobby as ada sees it: messages from bob, ada's own message on the right, and two users online.](docs/screenshot.png)

It rebuilds the chat from Andros' article [A real-time chat in Django, without Channels](https://en.andros.dev/blog/877489ba/a-real-time-chat-in-django-without-channels/).
His version uses django-asgi-realtime.
[docs/blogpost.md](docs/blogpost.md) compares the two.

The project was generated from [django-project-starter](https://github.com/oliverandrich/django-project-starter).
It uses htmx 4 with its hx-sse extension, and Tailwind CSS with daisyUI.

## Run it

You need [mise](https://mise.jdx.dev/) and a running PostgreSQL server.

```sh
mise trust
mise run bootstrap   # .env, dependencies, database, demo users, CSS
mise run runserver
```

Open <http://127.0.0.1:8000/> in two browsers, or in a normal and a private window.
Log in as `ada`, `bob` or `carol`, each with the password `a-long-password`.
`runserver` streams, since [django-granian-asgi](https://github.com/oliverandrich/django-granian-asgi) runs it on granian.

## Where to look

| File | What it shows |
|---|---|
| `chat/topics.py` | Topic names: `room:<slug>` for the three rooms, `dm:<id>:<id>` for two users. `may_read()` decides who may read one. |
| `chat/events.py` | `can_subscribe()` lets a stream open when `may_read()` or the package default allows the topic. |
| `chat/views.py` | `_chat()` reads `stream_position()` before the history, so no message falls between the two. |
| `chat/views.py` | `send()` checks `may_read()`, stores the message and calls `broadcast(topic, html)`. |
| `chat/templates/chat.html` | `sse_attrs` opens the stream of the topic, from the position of the rendered history. |
| `chat/templates/chat.html` | The partial `broadcast` appends a message to `#messages`, unless the page shows it already. |
| `chat/events.py` | `show_who_is_here()` sends the online list through `abroadcast_present()` with `latest="online"`. |
| `chat/apps.py` | Connects `show_who_is_here()` to the `presence_changed` signal. |
| `chat/settings.py` | `PG_SSE` names `can_subscribe()` and tracks presence on `room:` and `dm:` topics. |
| `assets/js/chat.js` | Marks the reader's own messages, since every reader of a topic receives the same HTML. |

`broadcast()` sends after the transaction commits.
A reconnecting browser replays the messages it missed from the table `django_pg_sse_streamevent`.

## Load test

`loadtest/sse_load.py` opens many streams and measures how long each message takes to reach all of them.
The clients share the sessions of ada, bob and carol, like browser tabs.
They read `room:lobby`, and ada sends through `/send/`.
It is a standalone uv script, so the project needs no extra dependency.

Use a database of its own, so the load messages stay out of the development chat.
Run the server without `DEBUG`, as `runserver` adds a browser-reload stream per tab.

```sh
export DATABASE_URL=postgres:///chat_load
uv run python manage.py createdb
uv run python manage.py migrate
uv run python manage.py seed_demo
uv run python manage.py collectstatic --no-input
ulimit -n 65536
DEBUG=false SECRET_KEY=local-load-test ALLOWED_HOSTS=127.0.0.1 GRANIAN_PORT=8002 .venv/bin/python manage.py runprodserver
```

The server starts through `.venv/bin/python`, not `uv run`.
`uv run` passes through mise, which loads `.env` and its `DEBUG=true` over the shell's value.
`seed_demo` needs exactly that `DEBUG`.

Outside `DEBUG` the app expects a TLS proxy in front of it.
The script sends the proxy's `X-Forwarded-Proto` header and an `https` origin itself.

In a second shell:

```sh
ulimit -n 65536
uv run loadtest/sse_load.py --base http://127.0.0.1:8002 --clients 1000 --ramp 100 --rate 10 --duration 20
```

granian handles at most `GRANIAN_BACKPRESSURE` requests per worker at once, and every open stream is one.
`runprodserver` sets 8192.

Results with one fresh worker per run, client and server on one MacBook, PostgreSQL local.
The script opened 100 streams per second and sent 10 messages per second for 20 seconds:

| Clients | Connected after | Lost | Latency p50 / p99 | Worker RSS |
|---|---|---|---|---|
| 1000 | 10.4 s | 0 | 26 / 65 ms | 320 MB |
| 2000 | 20.6 s | 0 | 43 / 138 ms | 461 MB |

Both runs connected as fast as the streams arrived.
The worker started at 77 MB.

## Updating from the starter

`uvx copier update --trust` pulls later changes of the starter into this project.
`--trust` lets Copier run `.mise/tasks/license --fix` afterwards; without it, Copier refuses.

## License

This project is licensed under the [MIT License](LICENSE).
