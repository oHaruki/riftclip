"""Games that do not tell when a match starts: recorded from opening to closing. Never touches the game itself."""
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


class Session:
    """One recording, with the same face to the recorder as league.Highlighter."""
    patience, label = 1, "Full session"

    def __init__(self, config, game, hwnd=None):
        self.config, self.game, self.hwnd = config, game, hwnd
        self.info = {"champion": "", "champion_key": "", "mode": "", "kda": ""}
        self.timeline, self.result, self.began = [], "", time.time()

    def poll(self):
        return [] if win32gui.IsWindow(self.hwnd) and time.time() - self.began < MAX_LENGTH else None

    def pressed(self, at):
        """The key comes after the fight, the marker belongs where the clip begins."""
        self.timeline.append([at - self.config["hotkey_seconds"] + LEAD, "mark", "Marker"])

    def due(self, now, force=False):
        return None

    def until(self):
        """Nothing after this moment belongs to the recording."""
        return float("inf")

    def title(self, seconds):
        s = round(seconds)
        length = f"{s // 3600}:{s // 60 % 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"
        return f"{self.info['mode'] or NAMES[self.game]}, {length}"

    def clip_title(self, clip):
        return f"{clip['label']} {'on' if self.info['mode'] else 'in'} {self.info['mode'] or NAMES[self.game]}"
