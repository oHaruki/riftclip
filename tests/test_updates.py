import unittest
from types import SimpleNamespace
from unittest import mock

from riftclip import updates


class Newer(unittest.TestCase):
    def offer(self, tag, current="0.9.0", on=True):
        u = updates.Updates(SimpleNamespace(config={"check_updates": on}))
        u.latest = tag
        with mock.patch.object(updates, "__version__", current):
            return u.newer()

    def test_only_newer_versions_are_offered(self):
        self.assertEqual(self.offer("v0.10.0"), "0.10.0")  # not compared as text
        for tag in ("v0.9.0", "v0.8.9", "", "nightly", "v1.0.0-beta", "<b>9.9.9</b>"):
            self.assertEqual(self.offer(tag), "", tag)
        self.assertEqual(self.offer("v0.10.0", on=False), "")

    def test_a_failed_check_keeps_the_last_answer(self):
        u = updates.Updates(None)
        u.latest = "v1.0.0"
        for answer in ({"side_effect": updates.requests.ConnectionError}, {"return_value": SimpleNamespace(ok=False)},
                       {"return_value": SimpleNamespace(ok=True, json=lambda: [])}):
            with mock.patch.object(updates.requests, "get", **answer):
                u.check()
            self.assertEqual(u.latest, "v1.0.0")
