"""Follows Tarkov raids through the log files the game writes. Never touches the game itself."""
import os
import re
import winreg
from datetime import datetime
from pathlib import Path

import win32gui

MAPS = {"city": "Streets of Tarkov", "customs": "Customs", "factory_day": "Factory", "factory_night": "Factory (night)",
        "icebreaker": "Icebreaker", "laboratory": "The Lab", "laboratory_dark": "The Lab (dark)", "labyrinth": "The Labyrinth",
        "lighthouse": "Lighthouse", "rezerv_base": "Reserve", "sandbox": "Ground Zero", "sandbox_high": "Ground Zero",
        "sandbox_start": "Ground Zero", "shopping_mall": "Interchange", "shoreline": "Shoreline", "terminal": "Terminal", "woods": "Woods"}
MAP = re.compile(r"scene preset path:maps/(\w+?)(?:_preset)?\.bundle")
BEGIN = "|GameStarted"
# whichever comes first; the profile is loaded again after every raid
END = ("GC mode switched to Enabled", "PrepareSelectedProfileLocally", "CompleteSelectedProfile", "scene preset path")
LEAD = 8  # the page starts this many seconds before a moment


def find_game():
    found = []

    def check(hwnd, _):
        if win32gui.GetClassName(hwnd) == "UnityWndClass" and win32gui.GetWindowText(hwnd).replace(" ", "").casefold() == "escapefromtarkov":
            found.append(hwnd)
    win32gui.EnumWindows(check, None)
    return found[0] if found else None


def find_logs():
    if os.environ.get("RIFTCLIP_TARKOV_LOGS"):
        return Path(os.environ["RIFTCLIP_TARKOV_LOGS"])
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\EscapeFromTarkov") as key:
            return Path(winreg.QueryValueEx(key, "InstallLocation")[0]) / "Logs"
    except OSError:
        return None


class Log:
    """Reads what the running game appends to its application log."""

    def __init__(self):
        self.path, self.at, self.rest = None, 0, b""
        self.map, self.raid, self.ended = "", False, 0.0

    def _newest(self):
        root = find_logs()
        try:
            # by date, the hour in the names has no leading zero
            folder = max((f for f in os.scandir(root) if f.is_dir()), key=lambda f: f.stat().st_ctime)
            return max(Path(folder.path).glob("*application_*.log"), default=None)
        except (OSError, TypeError, ValueError):
            return None  # not installed or never started

    def skip(self):
        """The game is closed: whatever the log says so far is over, even after a crash in a raid."""
        self.path, self.raid, self.rest = self._newest(), False, b""
        try:
            with open(self.path, "rb") as f:
                self.at = f.seek(0, os.SEEK_END)
        except (OSError, TypeError):
            self.at = 0

    def read(self):
        """True while a raid is running."""
        path = self._newest()
        if path != self.path:
            self.path, self.at, self.rest = path, 0, b""
            self.raid = False
        try:
            with open(path, "rb") as f:
                f.seek(self.at)
                new = f.read()
        except (OSError, TypeError):
            return self.raid
        self.at += len(new)
        *lines, self.rest = (self.rest + new).split(b"\n")
        for line in lines:
            self.line(line.decode("utf-8", "replace"))
        return self.raid

    def line(self, text):
        if self.raid and any(e in text for e in END):
            self.raid = False
            try:
                self.ended = datetime.fromisoformat(text[:23]).timestamp()
            except ValueError:
                self.ended = 0.0
        found = MAP.search(text)
        if found:
            self.map = MAPS.get(found[1], found[1].replace("_", " ").title())
        elif BEGIN in text:
            self.raid = True


class Raid:
    """One raid, with the same face to the recorder as league.Highlighter."""
    game, patience, label = "tarkov", 1, "Full raid"

    def __init__(self, config, log):
        self.config, self.log = config, log
        self.info = {"champion": "", "champion_key": "", "mode": log.map, "kda": ""}
        self.timeline, self.result = [], ""

    def poll(self):
        return [] if self.log.read() and find_game() else None  # after a crash the log just stops

    def pressed(self, at):
        """The key comes after the fight, the marker belongs where the clip begins."""
        self.timeline.append([at - self.config["hotkey_seconds"] + LEAD, "mark", "Marker"])

    def due(self, now, force=False):
        return None

    def until(self):
        """Nothing after this moment belongs to the raid."""
        return self.log.ended if not self.log.raid and self.log.ended else float("inf")

    def title(self, seconds):
        s = round(seconds)
        length = f"{s // 3600}:{s // 60 % 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"
        return f"{self.info['mode'] or 'Raid'}, {length}"

    def clip_title(self, clip):
        return f"{clip['label']} on {self.info['mode']}" if self.info["mode"] else clip["label"]
