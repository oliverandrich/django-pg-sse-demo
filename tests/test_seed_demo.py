# SPDX-License-Identifier: MIT
import tempfile
from pathlib import Path

from django.core.management import CommandError, call_command
from django.test import TestCase, override_settings

from chat.models import User

NAMES = ("ada", "bob", "carol")
PASSWORD = "a-long-password"


@override_settings(DEBUG=True)
class SeedDemoTest(TestCase):
    def setUp(self):
        # The command logs to BASE_DIR/logs.
        base_dir = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(override_settings(BASE_DIR=base_dir))

    def test_creates_the_demo_users(self):
        call_command("seed_demo")
        for name in NAMES:
            with self.subTest(name=name):
                self.assertTrue(User.objects.get(username=name).check_password(PASSWORD))

    def test_keeps_users_that_exist(self):
        User.objects.create_user("ada", password="her-own-password")
        call_command("seed_demo")
        call_command("seed_demo")
        self.assertEqual(User.objects.filter(username__in=NAMES).count(), len(NAMES))
        self.assertTrue(User.objects.get(username="ada").check_password("her-own-password"))

    @override_settings(DEBUG=False)
    def test_refuses_outside_debug(self):
        # Known passwords must never reach a production database.
        with self.assertRaisesMessage(CommandError, "DEBUG"):
            call_command("seed_demo")
        self.assertFalse(User.objects.exists())
