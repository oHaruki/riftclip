import os
import unittest
from unittest import mock

from riftclip.games import NAMES, session
from riftclip.store import DEFAULTS, clean_config


class Sessions(unittest.TestCase):
    def test_running_programs(self):
        self.assertTrue(any(pid == os.getpid() and exe.startswith("python") for pid, exe in session.programs()))

    def find(self, exe, size=(0, 0, 1920, 1080), **config):
        with mock.patch.object(session, "programs", lambda: [(7, exe)]), \
             mock.patch.object(session.win32process, "GetWindowThreadProcessId", lambda _: (1, 7)), \
             mock.patch.multiple(session.win32gui, EnumWindows=lambda check, _: check(42, None),
                                 IsWindowVisible=lambda _: True, GetClientRect=lambda _: size):
            return session.find_game({**DEFAULTS, **config})

    def test_finds_the_window(self):
        self.assertEqual(self.find("cs2.exe"), ("cs2", 42))
        self.assertIsNone(self.find("cs2.exe", cs2=False))
        self.assertIsNone(self.find("cs2.exe", size=(0, 0, 640, 360)))  # splash screen
        self.assertIsNone(self.find("notepad.exe"))

    def test_session(self):
        with mock.patch.object(session.win32gui, "IsWindow", lambda _: True):
            s = session.Session(DEFAULTS, "cs2", 42)
            self.assertEqual(s.poll(), [])
            s.began -= session.MAX_LENGTH
            self.assertIsNone(s.poll())
        s.pressed(100)
        self.assertEqual(s.timeline, [[78, "mark", "Marker"]])
        self.assertEqual((s.title(3700), s.clip_title({"label": "Clip"})), ("Counter-Strike 2, 1:01:40", "Clip in Counter-Strike 2"))

    def test_every_game_can_be_switched_off(self):
        for game in NAMES.keys() - {"lol"}:
            self.assertFalse(clean_config({game: False}, DEFAULTS)[game])
