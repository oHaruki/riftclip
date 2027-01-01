"""Where games are installed."""
import json
import os
import re
import winreg
from pathlib import Path

MACHINE, USER = winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER
MOST = 16 << 20  # bytes of an old log that are read at once
UNINSTALL = r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"


def registry(root, path, name):
    try:
        with winreg.OpenKey(root, path) as key:
            return str(winreg.QueryValueEx(key, name)[0])
    except OSError:
        return ""


def steam(name):
    """The folder of a Steam game in every library that has it."""
    try:
        listed = (Path(registry(USER, r"Software\Valve\Steam", "SteamPath") or "-") / "steamapps/libraryfolders.vdf").read_text("utf-8")
    except OSError:
        return []
    libraries = {Path(p.replace("\\\\", "\\")) for p in re.findall(r'"path"\s+"(.+?)"', listed)}
    return [f for f in (p / "steamapps/common" / name for p in libraries) if f.is_dir()]


def epic(name):
    """The folder of a game from the Epic launcher."""
    found = []
    for item in (Path(os.environ.get("PROGRAMDATA", "C:/ProgramData")) / "Epic/EpicGamesLauncher/Data/Manifests").glob("*.item"):
        try:
            game = json.loads(item.read_text("utf-8"))
            if str(game.get("DisplayName", "")).lower().startswith(name.lower()):
                found.append(Path(game["InstallLocation"]))
        except (OSError, ValueError, KeyError, AttributeError):
            pass
    return found


def wargaming(prefix, name):
    """World of Tanks and World of Warships: the Game Center's list, the usual folder, Steam."""
    try:
        center = Path(os.environ.get("PROGRAMDATA", "C:/ProgramData")) / "Wargaming.net/GameCenter/preferences.xml"
        listed = re.findall(r"<working_dir>([^<]+)</working_dir>", center.read_text("utf-8", "replace"))
    except OSError:
        listed = []
    folders = [Path(p.strip()) for p in listed if prefix.lower() in p.lower()]
    folders += [*Path("C:/Games").glob(f"{prefix}*"), *steam(name)]
    return [f for f in dict.fromkeys(folders) if f.is_dir()]


class Tail:
    """Reads what a program appends to a log file."""

    def __init__(self):
        self.path, self.at, self.rest = None, 0, b""

    def skip(self, path):
        """Whatever it says so far is over."""
        self.path, self.rest = path, b""
        try:
            self.at = os.stat(path).st_size
        except (OSError, TypeError):
            self.at = 0

    def read(self, path):
        """The new lines. A file that was not there before is read from its start."""
        if path != self.path:
            self.path, self.at, self.rest = path, 0, b""
        try:
            with open(path, "rb") as f:
                size = f.seek(0, os.SEEK_END)
                if size < self.at:  # started over
                    self.at, self.rest = 0, b""
                if size - self.at > MOST:
                    self.at, self.rest = size - MOST, b""
                f.seek(self.at)
                new = f.read()
        except (OSError, TypeError):
            return []
        self.at += len(new)
        *lines, self.rest = (self.rest + new).split(b"\n")
        return lines


def newest(files):
    def age(f):
        try:
            return f.stat().st_mtime
        except OSError:
            return 0
    return max(files, key=age, default=None)
