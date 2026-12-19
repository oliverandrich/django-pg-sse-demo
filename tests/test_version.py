# SPDX-License-Identifier: MIT
from importlib import metadata

from django.test import SimpleTestCase

import chat


class VersionTest(SimpleTestCase):
    def test_the_package_reports_the_installed_version(self):
        # hatch-vcs writes the version from the git tag into the package metadata.
        self.assertEqual(chat.__version__, metadata.version("chat"))
