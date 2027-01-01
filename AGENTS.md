# AGENTS.md

Conventions for this Django project. They apply to people and coding agents alike.

## Layout

The project uses the [single folder layout](https://noumenal.es/notes/django/single-folder-layout/).
Models, views, admin, templates and commands live in the project package next to `settings.py`.
The project package is the directory named after the project.
It is itself the one Django app in `INSTALLED_APPS`.
`<package>.User`, a subclass of `AbstractUser`, is `AUTH_USER_MODEL`; account fields go there.
An email address belongs to one account at most, whatever its case.

Do not create apps by default.
Run `mise run manage startapp <name>` only when a part needs its own models and boundary.
A reusable app or a clearly separate domain justifies one. File size alone does not.

- `<package>/`: settings, URLs, views, models, admin, templates, locale, management commands
- `tests/`: the test suite
- `assets/`: static source files; `assets/css/tailwind.css` is generated
- `logs/`: log files of management commands, ignored by git

## Commands

Run everything through mise. It pins Python and uv, and loads `.env`.

```bash
mise run bootstrap       # first setup: .env, dependencies, database, CSS, git, pre-commit hook
mise run upgrade         # upgrade all dependencies
mise run runserver       # granian (ASGI) and Tailwind; Ctrl-C stops both
mise run migrate
mise run makemigrations
mise run shell           # Django shell with the models imported
mise run manage <args>   # any other manage.py command
mise run lint            # pre-commit: ruff, ty, django-upgrade, djade, license markers
mise run license --fix   # add the SPDX marker to files that lack it
mise run check           # ruff and ty alone, on tracked and untracked files
mise run test            # test suite with coverage, without the browser tests
mise run test-browser    # browser tests in Chromium
```

Run ruff and ty through `uv run` or `mise run check`, never bare.
A bare `ruff` or `ty` resolves through `PATH` and can be another version than `uv.lock` pins.
pre-commit and CI run the locked one, and editor extensions find it in `.venv`.

## License markers

Source files name their license in an SPDX line near the top: `SPDX-License-Identifier: MIT`.
A copied file keeps its license statement only through this line.
`.mise/tasks/license` checks the package, `tests/`, `assets/js/`, `.mise/tasks/` and `manage.py`.
Add directories or files to the check in `pyproject.toml`, such as `[tool.license]` with `extra-paths = ["assets/css"]`.
An extra path that does not exist or lies outside the project stops the check.
In a git repository the check leaves out ignored files, such as the built `tailwind.css`.
The line follows a shebang or a build directive.
Django templates carry it as a `{# #}` comment in front of their first line, so it renders nothing.
Files of a type without comments, such as JSON or images, carry none.
pre-commit runs the check; `mise run license --fix` adds missing lines, also to new migrations.
After a change of the license, `--fix` replaces the license each line names.

## Done means checked

Run `mise run lint`, `mise run test` and `mise run test-browser` before calling a change done.
All three run in CI on every pull request.

## Version

The version comes from the git tag, such as `v1.2.0`, through hatch-vcs.
`<package>.__version__` reads it from the package metadata of the editable install.
Without a tag the version is `0.0.0`.

## Configuration

Settings read the environment through environs, following the 12-factor approach.
`.env` holds local values and is ignored by git.
Add new settings as environment variables with a development default.
Do not add a second settings module per environment.

The database is PostgreSQL, through psycopg 3.
`DATABASE_URL` defaults to `postgres:///<package>` over the local Unix socket.
`mise run manage createdb` creates that database.
`mise run bootstrap` calls it and then migrates.
Tests need a running PostgreSQL server and the CREATEDB privilege.
Django's connection pool is on; `DATABASE_POOL=false` turns it off for PgBouncer in transaction mode.
Each process holds 1 to 10 connections, set by `DATABASE_POOL_MIN_SIZE` and `DATABASE_POOL_MAX_SIZE`.
Under ASGI each concurrent sync view holds one, so the maximum caps concurrent requests per process.

`EMAIL_URL` configures email and defaults to `console:`.
`<package>/email_url.py` turns it into the `MAILERS` setting.
Django 6.1 deprecates the `EMAIL_*` settings, so settings.py sets none of them.
`DEFAULT_FROM_EMAIL` and `SERVER_EMAIL` set the sender addresses.
Without them, `?_default_from_email=` and `?_server_email=` in `EMAIL_URL` do.
The project sends no email, so settings.py silences Django's deploy check `mail.E001`.
That check refuses a development backend such as `console:` outside `DEBUG`.
Once the project sends email, remove the entry from `SILENCED_SYSTEM_CHECKS`.
Then set `EMAIL_URL` to a mail server in production, or `mail.E001` stops the start.

The default cache is Django's `DatabaseCache` in the table `django_cache`.
`migrate` creates it through a pre_migrate receiver in `<package>/cache.py`.
The table exists before the first migration runs, so data migrations may use the cache.
The table is UNLOGGED: writes skip the WAL, and a crash empties it.
Standbys do not replicate UNLOGGED tables, so read replicas cannot serve the cache.
It holds up to 10000 entries; `CACHE_URL=db://django_cache?max_entries=N` changes that.

## Logging

structlog formats every record, through django-structlog and `<package>/log_config.py`.
`LOG_FORMAT` is `json` or `console`; the default is `console` in `DEBUG` and `json` otherwise.
`LOG_LEVEL` defaults to `INFO`.
JSON output is one object per line on stderr, with `request_id` and `user_id` bound per request.
There is no access log: request start, 2xx and 3xx log at `DEBUG`, 4xx at `WARNING`, 5xx at `ERROR`.
A request line holds only the method and the path, without query string, user agent or client address.
`log_config.request_without_query` applies the same to request objects from Django's own loggers.
Management commands keep their own log files under `logs/`.

## Frontend

Pages are rendered on the server.
htmx adds interactivity; there is no JavaScript build step and no SPA framework.
htmx 4 and its hx-sse extension are vendored in `assets/vendor/htmx`.
`mise run update-htmx <version>` replaces them after checking the npm checksum.
Both load without `defer`, so htmx starts at `DOMContentLoaded`, after hx-sse registered.
Deferred, htmx starts in a timer that can run first, and a stream then never connects.
django-htmx provides `request.htmx` and, in `DEBUG`, shows error pages for failed htmx requests.
Do not use its `{% htmx_script %}` tag: it loads the htmx bundled with django-htmx.
htmx 4 passes attributes to descendants only with the `:inherited` suffix, as in `hx-boost:inherited`.
`assets/js/csrf.js` sets the `X-CSRFToken` header on every htmx request from the `csrftoken` cookie.
The cookie follows the token rotation in `login()`, which a token fixed in the page does not.
Keep `CSRF_COOKIE_HTTPONLY` off, so the script can read the cookie.
Every page sets that cookie, which makes responses vary on `Cookie`.
`CONTENT_SECURITY_POLICY` in settings.py sets the Content Security Policy.
Outside `DEBUG` responses enforce it, unless a view overrides it with `csp_override`.
In `DEBUG` responses only report violations in the browser console.
django-htmx shows the error page of a failed htmx request through `eval()` and inline styles.
Scripts and styles load only from the site's own origin.
The policy blocks inline `<script>` elements, `style` attributes, `javascript:` URLs and `eval()`.
Put JavaScript into a file under `assets/js/` and load it with `{% static %}`.
htmx attributes that evaluate JavaScript need `CSP.UNSAFE_EVAL` in `script-src`.
Examples are `hx-on` and event filters in `hx-trigger`, such as `click[ctrlKey]`.
A nonce does not help with boosted links: the browser keeps the first page's nonce.
The browser tests fail on any violation of the policy.
htmx 4 swaps 4xx and 5xx responses, and requests time out after 60 seconds.
Tailwind CSS with daisyUI comes from django-tailwind-cli, which needs no Node.js.
`base.html` enables `hx-boost` for the whole page.
`assets/favicon.svg` is a generic icon that `base.html` links; replace it with the project's own.

The project runs on ASGI, under granian: `runserver` in development, `runprodserver` in production.
Both commands come from `django-granian-asgi`, which stands before `django.contrib.staticfiles` in `INSTALLED_APPS`.
Write views as sync functions unless they wait, such as a server-sent event stream.
`mise run runserver` keeps the terminal on stdin, so `breakpoint()` stops in a view.

The template builtins include `i18n`, `static` and `heroicons`.
Templates use them without `{% load %}`.

## Management commands

Write commands as django-click functions with `@command()` from `<package>/management/base.py`.
`@command()` adds a rotating log file in `logs/`, the system checks and `--skip-checks`.
`@pass_logger` passes the command's logger in as `logger`.

```python
import djclick as click

from <package>.management.base import command, pass_logger


@command()
@click.argument("source")
@pass_logger
def main(logger, source):
    logger.info("importing from %s", source)
```

## Live updates

[django-pg-sse](https://github.com/oliverandrich/django-pg-sse) pushes server-sent events over PostgreSQL LISTEN/NOTIFY.
[Its docs](https://django-pg-sse.readthedocs.io/) cover the API, the [settings](https://django-pg-sse.readthedocs.io/en/latest/settings.html) and [deployment](https://django-pg-sse.readthedocs.io/en/latest/deployment.html).
This section covers the project's wiring.

`broadcast(topic, data)` sends after the current transaction commits; a rollback sends nothing.
`broadcast(..., immediate=True)` sends at once, even if the transaction rolls back.
It needs the setting `IMMEDIATE_DATABASE`; see [Sending now](https://django-pg-sse.readthedocs.io/en/latest/sending-now.html).
Render HTML from a template partial, such as `render_to_string("chat.html#message", context)`.
A page opens one stream for all its topics: `hx-sse:connect="{% url 'pg_sse:stream' %}?topic=a&topic=b"`.
htmx swaps each message; elements with `hx-swap-oob` or `<hx-partial>` update the page anywhere.

```html
<ul id="messages"></ul>
<div hx-sse:connect="{% url 'pg_sse:stream' %}?topic=room:{{ room.pk }}"></div>
```

```python
from django_pg_sse import broadcast

html = '<ul id="messages" hx-swap-oob="beforeend"><li id="message-7">Hi</li></ul>'
broadcast(f"room:{room.pk}", html)
```

`broadcast_json(topic, value, event="name")` sends JSON in a named event for client code.
htmx dispatches it as a DOM event on the stream element; `event.detail.data` holds the JSON.
Event names starting with `pg-sse:` are reserved for the package.

`can_subscribe()` in `<package>/events.py` decides who may read a topic.
`public:…` is open to everyone, `user:<id>` to that user; every other kind stays closed.
Add a case for each new kind of topic, such as chat rooms with a membership check.
A refused topic gets a 403 with an empty body.
In `DEBUG`, django-htmx replaces the page with that error response, so the page turns blank.
It runs when a stream opens, so taking access away needs `close_streams(user=...)` or `close_streams(session=...)`.
Each closed stream receives an event named `closed`, and htmx reconnects through the check again.
Add `hx-sse:close="closed"` to a stream element that should stop instead.
Logging out closes the streams of that session.
Call `close_streams(user=...)` after a password change, so other sessions lose their streams.
Logging in as another user without logging out first closes nothing: Django drops the old session key without a signal.

Every event is stored, so a reconnecting browser receives the events it missed.
`EVENTS_RETENTION_HOURS` (default 24) sets how far back that reaches.
Run `manage.py prune_stream_events` hourly, such as from cron, to delete older events.
A page can show an element before its stream delivers the same event, such as after the hub reconnects.
htmx 4 appends with `beforeend` without comparing ids, so guard the target:
`hx-swap-oob='beforeend target:"#messages:not(:has(> #message-7))"'`.
Each granian worker holds up to 2 + `PG_SSE["STREAM_CONNECTIONS"]` (default 4) connections for the streams.
They come on top of Django's pool.

## Login

`/login/` offers the methods in `settings.LOGIN_METHODS`: password.
`LoginView` in `<package>/login.py` shows them on one page.
Logging out is a POST to `/logout/`.

Django's login form checks username and password.

`manage.py seed_demo` creates the demo users ada, bob and carol with the password `a-long-password`.
It leaves existing users alone and refuses to run without `DEBUG`.
`mise run bootstrap` runs it after `migrate`.

## Tests

Tests use Django's test framework with django-test-plus and model-bakery.
The test runner in `<package>/test_runner.py` adds rich output.
It also swaps the manifest static storage for a plain one, so tests need no `collectstatic`.
It sets the default task backend to `ImmediateBackend`, so enqueued tasks run inside the test.
Write a failing test before a fix or a feature.

Browser tests drive Chromium through Playwright and carry the tag `browser`.
`mise run test` leaves them out; `mise run test-browser` runs only them.
`uv run python -m playwright install chromium` downloads the browser once.
They subclass `tests.browser.BrowserTestCase`, which fails a test on any uncaught page error.
Test a change to a template, CSS or JavaScript there; the test client sees no htmx.
`new_page()` opens a page in a context of its own, such as for a second user, with the same checks.
The live server speaks WSGI and cannot stream, so `BrowserTestCase` aborts requests to `/events/`.
A test of a stream runs against `manage.py runprodserver` and sets `block_streams = False`.

Tests of the page infrastructure, such as htmx, CSRF, the CSP and the login, use `tests/urls.py`.
It adds a page at `/` that renders `base.html`, so the project may serve anything at its own `/`.
`tests/test_views.py` tests the project's own start page.

## Production

`manage.py runprodserver` runs granian over ASGI on port 8000.
Before each start, run `manage.py check --deploy --fail-level ERROR`, then `manage.py migrate`.
The check fails on errors only; Django's own deploy checks are warnings.
Deployments run behind Caddy, which terminates TLS and compresses pages.
Outside `DEBUG`, Django takes the scheme from the proxy's `X-Forwarded-Proto` header.
The proxy must therefore be the only way to reach the app.
A client that reaches the app directly could set the header itself.
Outside `DEBUG`, session and CSRF cookies are secure, and plain HTTP redirects to HTTPS.
`SECURE_HSTS_SECONDS` turns on HSTS and defaults to 0.
Browsers keep HSTS for its whole term, so the operator sets it.
Outside `DEBUG`, servestatic serves `STATIC_ROOT` and `MEDIA_ROOT` in front of Django, through `wrap()` of `django-static-bundle` in `<package>/asgi.py`.
`collectstatic` keeps only files with a content hash in their name, plus the manifest.
It writes `.br`, `.gz` and `.zstd` copies of each, and servestatic sends the smallest one the browser accepts.
Hashed static files get an immutable ten-year cache.
Media gets an `ETag` and `Cache-Control: no-cache`, so browsers revalidate; `wrap()` takes `media_max_age` to change that.
Media skips Django's middleware, so `wrap()` adds `nosniff` and a sandboxing CSP itself.
Media responses carry no `Access-Control-Allow-Origin`, so other origins cannot read them through `fetch`.
servestatic serves nothing outside `MEDIA_ROOT`.
A `STATIC_URL` or `MEDIA_URL` with a host, such as an S3 bucket, turns that part off.
Reference static files only through `{% static %}`; a hard-coded `/static/...` path gets a 404.
In `DEBUG`, Django serves static files from the app directories without `collectstatic`.
Under `mise run runserver` they carry `Cache-Control: no-cache`, so a browser fetches a rebuilt `tailwind.css` at once.
`runserver` without `--nostatic` serves them through Django's own handler, without that header.
`GRANIAN_*` environment variables configure granian, such as `GRANIAN_WORKERS`.
granian waits for open responses when it stops, and a server-sent event stream stays open.
`runprodserver` therefore kills a worker that has not stopped after 5 seconds.
`GRANIAN_WORKERS_KILL_TIMEOUT` overrides that.
`GRANIAN_BACKPRESSURE` limits the requests per worker that wait for Python. Open streams do not count.
granian's default is its backlog of 1024 divided by the workers.
While the queue is full, a new request waits for one second, then granian answers 503.
`SECRET_KEY` and `ALLOWED_HOSTS` must be set outside `DEBUG`.
`<package>/checks.py` reports them as `settings.E001` and `settings.E002`.
`settings.E001` stops every command that runs the system checks, the worker included.
`settings.E002` is a deploy check, so it stops `check --deploy`.
A start without `check --deploy` skips these deploy checks.

`GET /health` answers `{"status": "ok"}` without touching the database.
`GET /health/ready` also checks the database and the cache, and answers 503 when one fails.
`<package>/health.py` answers both before host validation, the HTTPS redirect, sessions and CSRF.
A health check on the loopback therefore passes without an entry in `ALLOWED_HOSTS`.
Point a health check at the web process, for example:
`python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health')"`.
