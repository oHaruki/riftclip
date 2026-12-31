import unittest

from riftclip.store import DEFAULTS, Store, clean_config


class Clips(unittest.TestCase):
    def test_version_moves_with_the_list_but_not_with_progress(self):
        store = Store()
        store.add(id="a", state="uploading", progress=0)
        before = store.version
        store.update("a", progress=.5)
        self.assertEqual(store.version, before)
        store.update("a", state="online", progress=1)
        self.assertGreater(store.version, before)
        store.db.close()


class Config(unittest.TestCase):
    def test_garbage_is_dropped(self):
        got = clean_config({"seconds_before": 9999, "hotkey": "rm", "mic": "yes", "x": 1}, DEFAULTS)
        self.assertEqual(got, {**DEFAULTS, "seconds_before": 40})
