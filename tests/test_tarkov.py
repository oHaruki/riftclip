import os
import tempfile
import unittest
from pathlib import Path

from riftclip.games import tarkov
from riftclip.store import DEFAULTS


class Raids(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        os.environ["RIFTCLIP_TARKOV_LOGS"] = str(self.folder)
        (self.folder / "log_1").mkdir()
        self.file = self.folder / "log_1" / "1 application_000.log"
        self.file.write_text("")
        self.log = tarkov.Log()

    def write(self, *lines):
        with open(self.file, "a") as f:
            f.write("".join(f"2026-12-27 21:31:53.896|1.4|Info|application|{x}" for x in lines))

    def test_raid(self):
        self.write("scene preset path:maps/shopping_mall.bundle rcid:x\n")
        self.assertFalse(self.log.read())
        self.write("GameStarted:140.38 real:1\n")
        self.assertTrue(self.log.read())
        self.assertEqual(self.log.map, "Interchange")
        raid = tarkov.Raid(DEFAULTS, self.log)
        self.assertEqual((raid.title(2213), raid.title(3700)), ("Interchange, 36:53", "Interchange, 1:01:40"))
        self.write("GC mode swit")  # half a line
        self.assertTrue(self.log.read())
        with open(self.file, "a") as f:
            f.write("ched to Enabled\n")
        self.assertFalse(self.log.read())
        self.assertEqual(raid.clip_title({"label": "Clip"}), "Clip on Interchange")
        self.assertLess(raid.until(), float("inf"))

    def test_crash_in_a_raid_is_not_a_new_raid(self):
        self.write("GameStarted:1\n")
        self.log.skip()
        self.assertFalse(self.log.read())
