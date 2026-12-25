# SPDX-License-Identifier: MIT
"""The chat end to end: users in Chromium against granian, the server that streams in production.

The live server of BrowserTestCase speaks WSGI and cannot hold a server-sent event stream open.
"""

import os
import socket
import subprocess
import sys
import time
from pathlib import Path

from django.conf import settings
from django.db import connection
from django.urls import reverse
from playwright.sync_api import expect

from chat.models import Message, User
from tests.browser import BrowserTestCase

HOST = "127.0.0.1"
# libpq environment variables for the Django settings a database URL without a server leaves out.
PG_VARIABLES = {"PGHOST": "HOST", "PGPORT": "PORT", "PGUSER": "USER", "PGPASSWORD": "PASSWORD"}


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind((HOST, 0))
        return probe.getsockname()[1]


class ChatTest(BrowserTestCase):
    # granian streams, so the pages keep their streams.
    block_streams = False

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        port = free_port()
        cls.granian_url = f"http://{HOST}:{port}"
        cls.granian_log = Path(settings.BASE_DIR) / "logs" / "test_browser_chat.log"

        database = connection.settings_dict
        env = {
            **os.environ,
            # The test database, whose rows TransactionTestCase commits.
            "DATABASE_URL": f"postgres:///{database['NAME']}",
            # The URL names no server; libpq takes it from these, such as a TCP host in CI.
            **{
                variable: str(database[key])
                for variable, key in PG_VARIABLES.items()
                if database[key]
            },
            # DEBUG serves static files without collectstatic and sends the CSP as report-only.
            "DEBUG": "true",
            "GRANIAN_HOST": HOST,
            "GRANIAN_PORT": str(port),
            "GRANIAN_WORKERS_KILL_TIMEOUT": "1",
        }
        with cls.granian_log.open("wb") as log:
            cls.granian = subprocess.Popen(
                [sys.executable, "manage.py", "runprodserver"],
                cwd=settings.BASE_DIR,
                env=env,
                stdout=log,
                stderr=subprocess.STDOUT,
            )
        cls.addClassCleanup(cls._stop_granian)

        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            if cls.granian.poll() is not None:
                raise AssertionError(f"granian exited:\n{cls.granian_log.read_text()}")

            with socket.socket() as probe:
                if probe.connect_ex((HOST, port)) == 0:
                    return

            time.sleep(0.1)

        raise AssertionError(f"granian did not listen on {port}")

    @classmethod
    def _stop_granian(cls):
        cls.granian.terminate()
        try:
            cls.granian.wait(10)
        except subprocess.TimeoutExpired:
            cls.granian.kill()
            cls.granian.wait()

    def url(self, path: str) -> str:
        return f"{self.granian_url}{path}"

    def setUp(self):
        super().setUp()
        for name in ("ada", "bob", "carol"):
            User.objects.create_user(name, password="a-long-password")
        self.ada = self.page
        self.bob = self.new_page()

    def log_in(self, page, username):
        page.goto(self.url(reverse("login")))
        page.get_by_label("Username").fill(username)
        page.get_by_label("Password").fill("a-long-password")
        page.get_by_role("button", name="Log in").click()
        page.wait_for_url(self.url(reverse("room", args=["lobby"])))

    def send(self, page, text):
        page.get_by_placeholder("Write a message…").fill(text)
        page.get_by_role("button", name="Send").click()

    def test_a_room_message_reaches_the_other_user(self):
        self.log_in(self.ada, "ada")
        self.log_in(self.bob, "bob")

        # Presence shows both users on both pages once both streams are open.
        for page in (self.ada, self.bob):
            expect(page.locator("#online")).to_contain_text("2 online")

        self.send(self.ada, "Hello from ada")
        on_bob = self.bob.locator("#messages .chat", has_text="Hello from ada")
        expect(on_bob).to_have_class("chat chat-start")

        on_ada = self.ada.locator("#messages .chat", has_text="Hello from ada")
        expect(on_ada).to_have_class("chat chat-end")
        expect(self.ada.get_by_placeholder("Write a message…")).to_have_value("")

    def test_a_direct_message_stays_between_two_users(self):
        carol_page = self.new_page()
        self.log_in(self.ada, "ada")
        self.log_in(self.bob, "bob")
        self.log_in(carol_page, "carol")

        self.ada.goto(self.url(reverse("direct", args=["bob"])))
        self.bob.goto(self.url(reverse("direct", args=["ada"])))
        expect(self.bob.locator("#online")).to_contain_text("2 online")

        self.send(self.ada, "Just for bob")
        expect(self.bob.locator("#messages")).to_contain_text("Just for bob")

        # carol sends in the lobby, so her stream has delivered something by now.
        self.send(carol_page, "carol was here")
        expect(carol_page.locator("#messages")).to_contain_text("carol was here")
        expect(carol_page.locator("#messages")).not_to_contain_text("Just for bob")

    def test_a_reloaded_page_shows_the_history(self):
        self.log_in(self.ada, "ada")
        self.send(self.ada, "Still here after a reload")
        expect(self.ada.locator("#messages")).to_contain_text("Still here after a reload")
        self.ada.reload()
        expect(self.ada.locator("#messages .chat-end")).to_contain_text("Still here after a reload")

    def fill_the_lobby(self):
        """More messages than the list shows at once, the newest last."""

        bob = User.objects.get(username="bob")
        Message.objects.bulk_create(
            Message(topic="room:lobby", author=bob, text=f"message {number}")
            for number in range(40)
        )

    def message(self, page, text):
        return page.locator("#messages .chat-bubble").get_by_text(text, exact=True)

    def test_a_long_history_opens_at_the_newest_message(self):
        self.fill_the_lobby()
        self.log_in(self.ada, "ada")
        expect(self.message(self.ada, "message 39")).to_be_in_viewport()
        expect(self.message(self.ada, "message 0")).not_to_be_in_viewport()

    def test_a_new_message_keeps_the_list_at_the_bottom(self):
        self.fill_the_lobby()
        self.log_in(self.ada, "ada")
        self.log_in(self.bob, "bob")
        expect(self.ada.locator("#online")).to_contain_text("2 online")

        self.send(self.bob, "fresh from bob")
        expect(self.message(self.ada, "fresh from bob")).to_be_in_viewport()

    def test_a_reader_who_scrolled_up_keeps_their_place(self):
        self.fill_the_lobby()
        self.log_in(self.ada, "ada")
        self.log_in(self.bob, "bob")
        expect(self.ada.locator("#online")).to_contain_text("2 online")

        self.message(self.ada, "message 1").scroll_into_view_if_needed()
        self.send(self.bob, "fresh from bob")
        expect(self.message(self.ada, "fresh from bob")).to_have_count(1)
        expect(self.message(self.ada, "message 1")).to_be_in_viewport()
        expect(self.message(self.ada, "fresh from bob")).not_to_be_in_viewport()

    def test_an_expired_session_leads_to_the_login(self):
        self.log_in(self.ada, "ada")

        # The stream is open. Opened without a session, it would get a 403 and blank the page.
        expect(self.ada.locator("#online")).to_contain_text("1 online")

        # Ends the session the way an expiry does; the CSRF cookie stays.
        self.ada.context.clear_cookies(name=settings.SESSION_COOKIE_NAME)
        self.send(self.ada, "Anyone there?")
        self.ada.wait_for_url(self.url(reverse("login")))
