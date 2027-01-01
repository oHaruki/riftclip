"""Games that give their matches away by the replay files they write: World of Tanks, World of Warships, Rainbow Six Siege, PUBG."""
import json
import os
import re
import time
from pathlib import Path

from . import places
from .places import newest
from .session import Live, Tracker

DEMOS = Path(os.environ.get("LOCALAPPDATA", "")) / "TslGame/Saved/Demos"
PUBG_MAPS = {"baltic": "Erangel", "erangel": "Erangel", "desert": "Miramar", "savage": "Sanhok", "dihorotok": "Vikendi", "tiger": "Taego",
             "kiki": "Deston", "neon": "Rondo", "chimera": "Paramo", "summerland": "Karakin", "heaven": "Haven"}


class Growing(Tracker):
    """A match runs for as long as files keep growing."""
    QUIET, AFTER = 30, 5

    def __init__(self):
        super().__init__()
        self.sizes, self.grown = None, 0

    def files(self):
        """The files to watch, None when the game is not found."""
        raise NotImplementedError

    def skip(self):
        super().skip()
        self.sizes = None

    def read(self):
        files = self.files()
        if files is None:
            return None
        now, sizes = time.time(), {}
        for f in files:
            try:
                sizes[f] = os.stat(f).st_size
            except OSError:
                pass
        # a finished file that appears or disappears is not a match, only one that is being written
        if self.sizes is not None and any(size > self.sizes.get(f, size) for f, size in sizes.items()):
            self.grown = now
            if not self.running():
                self.match = Live()
        elif self.running() and now - self.grown > self.QUIET:
            self.end(self.grown + self.AFTER)
        self.sizes = sizes
        return self.running()


class Tanks(Growing):
    def files(self):
        folders = places.wargaming("World_of_Tanks", "World of Tanks")
        return [f / "replays/temp.wotreplay" for f in folders] or None


class Siege(Growing):
    """Every round is written to a scratch folder while it runs. Between two rounds nothing happens for a while."""
    QUIET, AFTER = 150, 20

    def files(self):
        ubisoft = places.registry(places.MACHINE, r"SOFTWARE\WOW6432Node\Ubisoft\Launcher\Installs\635", "InstallDir")
        folders = [*([Path(ubisoft)] if ubisoft else []), *places.steam("Tom Clancy's Rainbow Six Siege")]
        return [x for f in folders for x in f.glob("DissectTmp/*.tmprec")] if folders else None


class Warships(Tracker):
    """The file with the players of a battle exists from its beginning to its end."""
    LONGEST = 1800  # older ones were left behind by a crash

    def read(self):
        folders = places.wargaming("World_of_Warships", "World of Warships")
        if not folders:
            return None
        file = newest([x for f in folders for x in (*f.glob("replays/tempArenaInfo.json"), *f.glob("replays/*/tempArenaInfo.json"))])
        try:
            playing = file is not None and time.time() - file.stat().st_mtime < self.LONGEST
        except OSError:
            playing = False
        if playing and not self.running():
            self.match = Live(self.kind(file))
        elif not playing:
            self.end(time.time())
        return self.running()

    @staticmethod
    def kind(file):
        try:
            return re.sub(r"(?<=[a-z])(?=[A-Z])", " ", str(json.loads(file.read_text("utf-8")).get("gameType") or ""))
        except (OSError, ValueError, AttributeError):
            return ""


class Pubg(Tracker):
    """The replay is only complete after the match, and says when that was. So everything is recorded and then cut to it."""
    late = True

    def __init__(self):
        super().__init__()
        self.known, self.found = None, False

    def skip(self):
        super().skip()
        self.known, self.found = None, False

    def read(self):
        return None

    def finished(self):
        """The next match that is over."""
        folders = {f.parent for f in DEMOS.glob("*/PUBG.replayinfo")}
        if self.known is None:
            self.known = folders
        for folder in sorted(folders - self.known):
            try:
                raw = (folder / "PUBG.replayinfo").read_bytes()
                info = json.loads(raw[raw.index(b"{"):raw.rindex(b"}") + 1])
                start, length = info["Timestamp"] / 1000, info["LengthInMS"] / 1000
            except (OSError, ValueError, KeyError, TypeError):
                continue  # still being written
            if info.get("bIsLive") or info.get("bIncomplete") or length <= 0:
                continue
            self.known.add(folder)
            self.found = True
            level = str(info.get("MapName") or "").lower().removesuffix("_main")
            match = Live(PUBG_MAPS.get(level, level.title()))
            match.began, match.ended = start, start + length + 5
            return match
        return None
