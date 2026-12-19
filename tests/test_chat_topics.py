# SPDX-License-Identifier: MIT
from django.contrib.auth.models import AnonymousUser
from django.test import RequestFactory, SimpleTestCase

from chat import events, topics
from chat.models import User


def request_by(user):
    request = RequestFactory().get("/events/")
    request.user = user
    return request


class TopicNameTest(SimpleTestCase):
    def test_a_room_topic_names_the_room(self):
        self.assertEqual(topics.room("python"), "room:python")

    def test_a_direct_topic_is_the_same_from_both_sides(self):
        self.assertEqual(topics.direct(User(pk=9), User(pk=3)), "dm:3:9")
        self.assertEqual(topics.direct(User(pk=3), User(pk=9)), "dm:3:9")


class RoomPolicyTest(SimpleTestCase):
    def test_a_logged_in_user_reads_every_room(self):
        for slug in topics.ROOMS:
            with self.subTest(slug):
                self.assertTrue(events.can_subscribe(request_by(User(pk=1)), f"room:{slug}"))

    def test_an_anonymous_visitor_reads_no_room(self):
        self.assertFalse(events.can_subscribe(request_by(AnonymousUser()), "room:lobby"))

    def test_an_unknown_room_stays_closed(self):
        self.assertFalse(events.can_subscribe(request_by(User(pk=1)), "room:secret"))


class DirectPolicyTest(SimpleTestCase):
    def test_both_users_read_their_conversation(self):
        self.assertTrue(events.can_subscribe(request_by(User(pk=3)), "dm:3:9"))
        self.assertTrue(events.can_subscribe(request_by(User(pk=9)), "dm:3:9"))

    def test_a_third_user_reads_nothing(self):
        self.assertFalse(events.can_subscribe(request_by(User(pk=5)), "dm:3:9"))

    def test_an_anonymous_visitor_reads_nothing(self):
        self.assertFalse(events.can_subscribe(request_by(AnonymousUser()), "dm:3:9"))

    def test_only_the_ordered_form_of_a_pair_is_open(self):
        # Two names for one conversation would split its messages and its presence.
        self.assertFalse(events.can_subscribe(request_by(User(pk=3)), "dm:9:3"))

    def test_a_conversation_with_oneself_stays_closed(self):
        self.assertFalse(events.can_subscribe(request_by(User(pk=3)), "dm:3:3"))

    def test_malformed_ids_stay_closed(self):
        for topic in ("dm:3", "dm:3:x", "dm:3:9:1", "dm::3", "dm:03:9"):
            with self.subTest(topic):
                self.assertFalse(events.can_subscribe(request_by(User(pk=3)), topic))
