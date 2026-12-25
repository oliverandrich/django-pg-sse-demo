# SPDX-License-Identifier: MIT
import re
from unittest import mock
from html import unescape
from urllib.parse import parse_qs, urlsplit

from django.test import TestCase
from django.urls import reverse
from django_pg_sse.messages import EventIds, Owner
from django_pg_sse.models import StreamEvent
from model_bakery import baker

from chat import topics, views
from chat.models import Message, User


class ChatTestCase(TestCase):
    def setUp(self):
        self.ada = baker.make(User, username="ada")
        self.bob = baker.make(User, username="bob")
        self.client.force_login(self.ada)

    def dm(self):
        return topics.direct(self.ada, self.bob)


class RoomPageTest(ChatTestCase):
    def test_a_visitor_must_log_in(self):
        self.client.logout()
        response = self.client.get(reverse("room", args=["lobby"]))
        self.assertRedirects(response, f"{reverse('login')}?next=/room/lobby/")

    def test_an_unknown_room_is_not_found(self):
        self.assertEqual(self.client.get(reverse("room", args=["secret"])).status_code, 404)

    def test_the_page_streams_its_topic(self):
        response = self.client.get(reverse("room", args=["python"]))
        self.assertContains(response, "/events/?topic=room%3Apython")

    def test_the_stream_replays_from_before_the_history_query(self):
        # A message committed after the history query must arrive through the replay.
        def present_after_a_broadcast(topic):
            StreamEvent.objects.create(topic=topic, data="late")
            return []

        with mock.patch.object(views, "present", present_after_a_broadcast):
            # StreamPositionMiddleware reads the position for requests that accept HTML.
            response = self.client.get(
                reverse("room", args=["python"]), headers={"accept": "text/html"}
            )

        url = re.search(r'hx-sse:connect="([^"]+)"', response.content.decode())
        assert url is not None, "the page opens no stream"
        [since] = parse_qs(urlsplit(unescape(url[1])).query)["since"]
        owner = Owner.of(user=str(self.ada.pk), session=self.client.session.session_key)
        position = EventIds(owner, ["room:python"]).unsign_position(since)
        assert position is not None, "the stream URL carries no valid position"

        self.assertLess(position, StreamEvent.objects.get(data="late").pk)

    def test_the_page_shows_the_room_history_oldest_first(self):
        baker.make(Message, topic="room:python", author=self.bob, text="first")
        baker.make(Message, topic="room:python", author=self.bob, text="second")
        baker.make(Message, topic="room:django", author=self.bob, text="elsewhere")

        response = self.client.get(reverse("room", args=["python"]))

        self.assertEqual([m.text for m in response.context["history"]], ["first", "second"])
        self.assertNotContains(response, "elsewhere")

    def test_the_history_holds_the_newest_fifty(self):
        baker.make(Message, topic="room:lobby", author=self.bob, _quantity=51)
        history = self.client.get(reverse("room", args=["lobby"])).context["history"]
        newest = Message.objects.order_by("-pk")[:50]
        self.assertEqual([m.pk for m in history], sorted(m.pk for m in newest))

    def test_the_sidebar_links_the_other_users(self):
        response = self.client.get(reverse("room", args=["lobby"]))
        self.assertContains(response, reverse("direct", args=["bob"]))
        self.assertNotContains(response, reverse("direct", args=["ada"]))


class DirectPageTest(ChatTestCase):
    def test_the_page_streams_the_pair_topic(self):
        response = self.client.get(reverse("direct", args=["bob"]))
        self.assertEqual(response.context["topic"], self.dm())

    def test_the_page_shows_the_conversation(self):
        baker.make(Message, topic=self.dm(), author=self.bob, text="psst")
        baker.make(Message, topic="room:lobby", author=self.bob, text="loud")
        response = self.client.get(reverse("direct", args=["bob"]))
        self.assertEqual([m.text for m in response.context["history"]], ["psst"])

    def test_an_unknown_user_is_not_found(self):
        self.assertEqual(self.client.get(reverse("direct", args=["eve"])).status_code, 404)

    def test_a_conversation_with_oneself_is_not_found(self):
        self.assertEqual(self.client.get(reverse("direct", args=["ada"])).status_code, 404)


class SendTest(ChatTestCase):
    def send(self, topic, text):
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(reverse("send"), {"topic": topic, "text": text})

    def test_a_message_is_stored_under_the_sender(self):
        response = self.send("room:lobby", "  hello  ")
        self.assertEqual(response.status_code, 200)

        message = Message.objects.get()
        self.assertEqual(
            (message.topic, message.author, message.text), ("room:lobby", self.ada, "hello")
        )

    def test_a_message_is_broadcast_to_its_topic(self):
        self.send("room:lobby", "hello")
        event = StreamEvent.objects.get(topic="room:lobby")
        self.assertIn("hello", event.data)
        self.assertIn("ada", event.data)
        self.assertIn(f'id="message-{Message.objects.get().pk}"', event.data)

    def test_the_broadcast_escapes_the_text(self):
        self.send("room:lobby", "<script>alert(1)</script>")
        data = StreamEvent.objects.get(topic="room:lobby").data
        self.assertNotIn("<script>", data)
        self.assertIn("&lt;script&gt;", data)

    def test_a_direct_message_reaches_the_pair_topic(self):
        self.send(self.dm(), "psst")
        self.assertEqual(StreamEvent.objects.get().topic, self.dm())

    def test_a_foreign_conversation_is_forbidden(self):
        carol = baker.make(User, username="carol")
        response = self.send(topics.direct(self.bob, carol), "hi")

        self.assertEqual(response.status_code, 403)
        # htmx swaps error responses too, so the form must come back or the input is gone.
        self.assertContains(response, 'id="send"', status_code=403)
        self.assertContains(response, "You cannot write here.", status_code=403)
        self.assertFalse(Message.objects.exists())
        self.assertFalse(StreamEvent.objects.exists())

    def test_an_anonymous_visitor_is_sent_to_the_login(self):
        # An expired session must not swap the form away with an empty 403.
        self.client.logout()
        response = self.send("room:lobby", "hi")
        self.assertEqual(response.headers["HX-Redirect"], reverse("login"))
        self.assertFalse(Message.objects.exists())

    def test_an_empty_message_is_refused(self):
        response = self.send("room:lobby", "   ")
        self.assertEqual(response.status_code, 400)
        self.assertFalse(StreamEvent.objects.exists())

    def test_a_message_holds_at_most_500_characters(self):
        self.assertEqual(self.send("room:lobby", "x" * 500).status_code, 200)
        self.assertEqual(self.send("room:lobby", "x" * 501).status_code, 400)
        self.assertEqual(Message.objects.count(), 1)

    def test_only_post_is_allowed(self):
        self.assertEqual(self.client.get(reverse("send")).status_code, 405)
