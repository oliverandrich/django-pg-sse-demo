# SPDX-License-Identifier: MIT
from test_plus.test import TestCase


class SmokeTest(TestCase):
    def test_login_renders(self):
        self.get_check_200("login")

    def test_admin_login_renders(self):
        self.get_check_200("admin:login")
