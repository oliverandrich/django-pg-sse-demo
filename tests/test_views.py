# SPDX-License-Identifier: MIT
from django.urls import reverse
from test_plus.test import TestCase


class SmokeTest(TestCase):
    def test_home_leads_to_the_lobby(self):
        # The project's own start page; tests.urls serves the infrastructure tests.
        response = self.get("/")
        self.assertRedirects(
            response, reverse("room", args=["lobby"]), fetch_redirect_response=False
        )

    def test_admin_login_renders(self):
        self.get_check_200("admin:login")
