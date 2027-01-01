"""Games that write down when a match begins and ends: Deadlock, Hearthstone, World of Warcraft, Roblox."""
import os
import re
import time
from pathlib import Path

from . import places
from .places import Tail, newest
from .session import Live, Tracker

LOCAL = Path(os.environ.get("LOCALAPPDATA", ""))


class LogTracker(Tracker):
    def __init__(self):
        super().__init__()
        self.tail = Tail()

    def file(self):
        raise NotImplementedError

    def line(self, line):
        raise NotImplementedError

    def skip(self):
        super().skip()
        self.tail.skip(self.file())

    def read(self):
        for line in self.tail.read(self.file()):
            self.line(line)
        return self.running()


class Deadlock(LogTracker):
    """Only writes its log when it is started with -condebug."""
    LINE = re.compile(rb'(?:ChangeGameState|OnGameStateChanged):\s+(?P<state>\w+)|\[Client\] Map:\s+"(?P<map>[^"]+)"'
                      rb"|\[Client\] Created physics for\s+(?P<level>\S+)|(?P<watch>Playing Broadcast)"
                      rb"|(?P<over>Lobby\s+\d+\s+for\s+Match\s+\d+\s+destroyed|LoopMode:\s*menu)")
    AFTER = 15

    def __init__(self):
        super().__init__()
        self.level, self.watching, self.heard = "", False, False

    def file(self):
        return next((f for f in (g / "game/citadel/console.log" for g in places.steam("Deadlock")) if f.is_file()), None)

    def skip(self):
        super().skip()
        self.level, self.watching, self.heard = "", False, False

    def read(self):
        playing = super().read()
        return playing if self.heard else None

    def line(self, line):
        self.heard = True
        found = self.LINE.search(line)
        if not found:
            return
        if found["map"] or found["level"]:
            self.level = (found["map"] or found["level"]).decode("utf-8", "replace").lower()
            self.watching = False
            if self.level == "dl_hideout":
                self.end(time.time())
        elif found["watch"]:
            self.watching = True
        elif found["over"]:
            self.end(time.time())
        elif self.level != "dl_hideout" and not self.watching:
            state = found["state"].decode().lower()
            if state in ("matchintro", "gameinprogress", "inprogress") and not self.running():
                self.match = Live()
            elif state in ("postgame", "end"):
                self.end(time.time() + self.AFTER)


class Hearthstone(LogTracker):
    """Writes every game down when a settings file asks for it, the same way deck trackers use."""
    CONFIG = LOCAL / "Blizzard/Hearthstone/log.config"
    POWER = "[Power]\nLogLevel=1\nFilePrinting=True\nConsolePrinting=False\nScreenPrinting=False\nVerbose=True\n"
    LIMIT = "[Log]\nFileSizeLimit.Int=-1\n"  # otherwise the log just stops after a few games
    PLAYER = re.compile(rb"GameState\.DebugPrintGame\(\) - PlayerID=(\d+), PlayerName=(.+?)\s*$")
    HUMAN = re.compile(rb"PlayerID=(\d+) GameAccountId=\[hi=(\d+) lo=(\d+)\]")
    STATE = re.compile(rb"TAG_CHANGE Entity=(.+?) tag=(PLAYSTATE|STATE) value=(\w+)")
    AFTER = 8

    @staticmethod
    def folder():
        found = places.registry(places.MACHINE, places.UNINSTALL + r"\Hearthstone", "InstallLocation")
        return Path(found or "C:/Program Files (x86)/Hearthstone")

    def install(self, on, _port):
        folder = self.folder()
        if not folder.is_dir():
            return
        for file, section in ((self.CONFIG, self.POWER), (folder / "client.config", self.LIMIT)):
            try:
                have = file.read_text("utf-8") if file.exists() else ""
                if not on:
                    if have == section:  # anything else belongs to a deck tracker too
                        file.unlink()
                elif section.split("\n")[0].lower() not in have.lower():
                    file.parent.mkdir(parents=True, exist_ok=True)
                    file.write_text((have.rstrip() + "\n\n" if have.strip() else "") + section, "utf-8")
            except (OSError, ValueError):
                pass

    def file(self):
        logs = self.folder() / "Logs"
        return newest([*logs.glob("Hearthstone_*/Power.log"), *logs.glob("Power.log")])

    def line(self, line):
        if b"GameState." not in line:  # everything comes a second time from the PowerTaskList
            return
        if line.rstrip().endswith(b"CREATE_GAME"):
            self.end(time.time())
            self.match = Live()
            self.match.people, self.match.names = set(), {}
        elif not self.running():
            return
        elif found := self.HUMAN.search(line):
            if found[2] != b"0" or found[3] != b"0":
                self.match.people.add(found[1])
        elif found := self.PLAYER.search(line):
            if found[1] in self.match.people and found[2] != b"UNKNOWN HUMAN PLAYER":
                self.match.names[found[2]] = found[1]
        elif found := self.STATE.search(line):
            who, tag, state = found.groups()
            if tag == b"PLAYSTATE" and state in (b"WON", b"LOST") and len(self.match.names) == 1 and who in self.match.names:
                self.match.result = "win" if state == b"WON" else "loss"
            elif who == b"GameEntity" and tag == b"STATE" and state == b"COMPLETE":
                self.end(time.time() + self.AFTER)


class Warcraft(LogTracker):
    """The combat log: raid bosses, Mythic+ dungeons and arenas. The player switches it on with /combatlog."""
    LINE = re.compile(rb"  (ENCOUNTER|CHALLENGE_MODE|ARENA_MATCH)_(START|END)(?:,(.*))?")
    FIELDS = re.compile(r'"([^"]*)"|([^,]+)')
    AFTER = 8
    SILENCE = 600  # a dungeon that was given up has no end

    def __init__(self):
        super().__init__()
        self.active = 0

    def file(self):
        base = (places.registry(places.MACHINE, r"SOFTWARE\WOW6432Node\Blizzard Entertainment\World of Warcraft", "InstallPath")
                or "C:/Program Files (x86)/World of Warcraft/_retail_")
        return newest(Path(base).parent.glob("_*_/Logs/WoWCombatLog*.txt"))

    def read(self):
        at = self.tail.at
        super().read()
        if self.tail.at != at:
            self.active = time.time()
        elif self.running() and time.time() - self.active > self.SILENCE:
            self.end(self.active)
        return self.running()

    def line(self, line):
        found = self.LINE.search(line, 0, 80)
        if not found:
            return
        found = self.LINE.search(line)
        kind, edge = found[1].decode(), found[2]
        parts = [a or b for a, b in self.FIELDS.findall((found[3] or b"").decode("utf-8", "replace").strip())]
        now, running = time.time(), self.running() and self.match.kind
        if kind == "ENCOUNTER" and running == "CHALLENGE_MODE":
            if edge == b"END" and len(parts) > 4:
                self.match.timeline.append([now, "objective", f"{parts[1]} {'defeated' if parts[4] == '1' else 'wipe'}"])
        elif edge == b"START":
            if running == kind:  # the next round of a solo shuffle, or back in the same dungeon
                return
            self.end(now)
            name = {"ENCOUNTER": parts[1] if len(parts) > 1 else "",
                    "CHALLENGE_MODE": f"{parts[0]} +{parts[3]}" if len(parts) > 3 else "",
                    "ARENA_MATCH": parts[2] if len(parts) > 2 else ""}[kind]
            self.match = Live(name)
            self.match.kind, self.match.team = kind, parts[3] if kind == "ARENA_MATCH" and len(parts) > 3 else None
        elif running == kind:
            if kind == "ARENA_MATCH":
                if "Shuffle" not in self.match.mode and self.match.team and parts:
                    self.match.result = "win" if parts[0] == self.match.team else "loss"
            elif len(parts) > (4 if kind == "ENCOUNTER" else 1):
                self.match.result = "win" if parts[4 if kind == "ENCOUNTER" else 1] == "1" else "loss"
            self.end(now + self.AFTER)


class Roblox(LogTracker):
    """One recording for every server that is visited."""
    JOIN, LEAVE = b"[FLog::Output] ! Joining game", (b"leaveUGCGameInternal", b"Time to disconnect replication data")

    def file(self):
        return newest((LOCAL / "Roblox/logs").glob("*_Player_*.log"))

    def line(self, line):
        if self.JOIN in line:
            self.end(time.time())
            self.match = Live()
        elif any(x in line for x in self.LEAVE):
            self.end(time.time())
