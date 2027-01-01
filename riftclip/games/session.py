"""Finds the other games and records their matches, or from opening to closing where nothing tells when a match starts.

Never touches the game itself."""
import ctypes
import time
from ctypes import wintypes

import win32gui
import win32process

from . import NAMES, OTHERS

LEAD = 8  # the page starts this many seconds before a moment
MAX_LENGTH = 2 * 3600  # longer sessions are split, so they get uploaded and the disk does not fill up
MIN_SIZE = (800, 600)  # smaller windows are splash screens


class ProcessEntry(ctypes.Structure):
    _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
                ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
                ("th32ParentProcessID", wintypes.DWORD), ("pcPriClassBase", wintypes.LONG), ("dwFlags", wintypes.DWORD),
                ("szExeFile", wintypes.WCHAR * 260)]


kernel32 = ctypes.WinDLL("kernel32")
kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
kernel32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
for _step in (kernel32.Process32FirstW, kernel32.Process32NextW):
    _step.argtypes = [wintypes.HANDLE, ctypes.POINTER(ProcessEntry)]
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]


def programs():
    """(process id, program) of everything running. A list from Windows, no process is opened (anti-cheats dislike that)."""
    snapshot = kernel32.CreateToolhelp32Snapshot(2, 0)
    if snapshot == wintypes.HANDLE(-1).value:
        return []
    try:
        entry, found = ProcessEntry(dwSize=ctypes.sizeof(ProcessEntry)), []
        more = kernel32.Process32FirstW(snapshot, ctypes.byref(entry))
        while more:
            found.append((entry.th32ProcessID, entry.szExeFile.lower()))
            more = kernel32.Process32NextW(snapshot, ctypes.byref(entry))
        return found
    finally:
        kernel32.CloseHandle(snapshot)


def find_game(config):
    """(id, window) of the first running game that is switched on, or None."""
    wanted = {exe: game for game, (_, exes) in OTHERS.items() if config[game] for exe in exes}
    running = {pid: wanted[exe] for pid, exe in programs() if exe in wanted} if wanted else {}
    if not running:
        return None
    found = []

    def check(hwnd, _):
        game = running.get(win32process.GetWindowThreadProcessId(hwnd)[1])
        if game and win32gui.IsWindowVisible(hwnd):
            _, _, w, h = win32gui.GetClientRect(hwnd)
            if w >= MIN_SIZE[0] and h >= MIN_SIZE[1]:
                found.append((game, hwnd))
    win32gui.EnumWindows(check, None)
    return found[0] if found else None


class Live:
    """A match as far as the game tells about it."""

    def __init__(self, mode=""):
        self.mode, self.kda, self.result, self.timeline = mode, "", "", []
        self.ended = 0.0  # wall clock, may lie a few seconds ahead


class Tracker:
    """Knows whether a match is running. One per game, for as long as riftclip runs."""

    late = False  # only tells about a match when it is over

    def __init__(self):
        self.match = None

    def install(self, on, port):
        """Asks the game to report, where it has to be asked."""

    def running(self):
        return bool(self.match) and (not self.match.ended or time.time() < self.match.ended)

    def end(self, at):
        if self.match:
            self.match.ended = min(self.match.ended or at, at)

    def read(self):
        """True in a match, False in the menus, None when there is no telling."""
        raise NotImplementedError

    def skip(self):
        """The game is closed."""
        self.match = None


class Session:
    """One recording, with the same face to the recorder as league.Highlighter."""
    patience, label = 1, "Full session"

    def __init__(self, config, game, hwnd=None, tracker=None):
        self.config, self.game, self.hwnd, self.tracker = config, game, hwnd, tracker
        self.info = {"champion": "", "champion_key": "", "mode": "", "kda": ""}
        self.timeline, self.result, self.began = [], "", time.time()

    def poll(self):
        if self.tracker and self.tracker.read() is not None:
            return None  # the game started to tell about its matches
        return [] if win32gui.IsWindow(self.hwnd) and time.time() - self.began < MAX_LENGTH else None

    def pressed(self, at):
        """The key comes after the fight, the marker belongs where the clip begins."""
        self.timeline.append([at - self.config["hotkey_seconds"] + LEAD, "mark", "Marker"])

    def due(self, now, force=False):
        return None

    def since(self):
        """Nothing before this moment belongs to the recording."""
        return 0

    def until(self):
        """Nothing after this moment belongs to the recording."""
        return float("inf")

    def title(self, seconds):
        s = round(seconds)
        length = f"{s // 3600}:{s // 60 % 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"
        outcome = {"win": "Victory", "loss": "Defeat"}.get(self.result)
        return ", ".join(x for x in (self.info["mode"] or NAMES[self.game], outcome, length) if x)

    def clip_title(self, clip):
        return f"{clip['label']} {'on' if self.info['mode'] else 'in'} {self.info['mode'] or NAMES[self.game]}"


class Match(Session):
    """One match of a game with a tracker."""
    label = "Full match"

    def __init__(self, config, game, hwnd, tracker):
        super().__init__(config, game, hwnd, tracker)
        self.match = tracker.match
        self.taken = len(self.match.timeline)  # a second part of a long match only gets what is new
        self.take()

    def take(self):
        new = self.match.timeline[self.taken:]
        self.taken += len(new)
        self.timeline = sorted(self.timeline + new, key=lambda e: e[0])
        self.info["mode"], self.info["kda"], self.result = self.match.mode, self.match.kda, self.match.result

    def poll(self):
        self.tracker.read()
        self.take()
        over = self.tracker.match is not self.match or not self.tracker.running()
        return None if over or not win32gui.IsWindow(self.hwnd) or time.time() - self.began >= MAX_LENGTH else []

    def until(self):
        return self.match.ended or float("inf")


class Late(Session):
    """A game that says afterwards when the match was: recorded from the start, then cut to it."""
    FLUSH = 10  # seconds a closed game gets to finish its replay

    def __init__(self, config, game, hwnd, tracker):
        super().__init__(config, game, hwnd, tracker)
        self.match = None

    def poll(self):
        for _ in range(self.FLUSH):
            self.match = self.tracker.finished()
            if self.match:
                self.label, self.info["mode"] = "Full match", self.match.mode
                return None
            if win32gui.IsWindow(self.hwnd):
                break
            time.sleep(1)
        return super().poll()

    def since(self):
        if self.match:
            return self.match.began
        return float("inf") if self.tracker.found else 0  # only menus are left after the last match

    def until(self):
        return self.match.ended if self.match else float("inf")
