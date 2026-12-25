# SPDX-License-Identifier: MIT
from unittest import mock

from django.test import SimpleTestCase
from django_pg_sse.presence import Presence, presence_changed

from chat import events

ONLINE = [Presence("user:1", {"name": "ada"}), Presence("user:2", {"name": "bob"})]


@mock.patch.object(events, "abroadcast_present")
class ShowWhoIsHereTest(SimpleTestCase):
    async def test_the_topic_receives_its_online_list(self, abroadcast_present):
        await events.show_who_is_here(
            Presence, topic="room:lobby", joined=ONLINE[1:], left=(), updated=()
        )
        [(topic, render), kwargs] = abroadcast_present.await_args

        self.assertEqual(topic, "room:lobby")
        # A replay sends only the newest list, not each one the tab missed.
        self.assertEqual(kwargs, {"latest": "online"})

        html = render(ONLINE)
        self.assertIn('id="online"', html)
        self.assertIn('hx-swap-oob="true"', html)
        self.assertIn("2 online", html)
        self.assertIn("ada", html)
        self.assertIn("bob", html)


class WiringTest(SimpleTestCase):
    def test_the_receiver_listens_to_presence_changes(self):
        sync_receivers, async_receivers = presence_changed._live_receivers(Presence)
        self.assertIn(events.show_who_is_here, async_receivers)
