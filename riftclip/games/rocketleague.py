"""Rocket League: the official Stats API, a local connection on which the game reports the match.

It is switched on by a number in a settings file of the game, which reads it when it starts.
"""
import json
import re
import socket
import time

from . import places
from .session import Live, Tracker

PORT = 49123
AFTER = 10  # seconds after the last goal that are kept
RATE = re.compile(rb"(?im)^([ \t]*PacketSendRate[ \t]*=[ \t]*)([\d.]+)")
OFF, ON = b"0", b"2"  # updates per second; goals are reported at once anyway
ARENAS = {"stadium": "DFH Stadium", "eurostadium": "Mannfield", "park": "Beckwith Park", "trainstation": "Urban Central",
          "utopiastadium": "Utopia Coliseum", "wasteland": "Wasteland", "neotokyo": "Neo Tokyo", "underwater": "AquaDome",
          "cs": "Champions Field", "beach": "Salty Shores", "farm": "Farmstead", "chn": "Forbidden Temple", "arc": "Starbase Arc",
          "shattershot": "Core 707", "hoopsstadium": "Dunk House", "music": "Neon Fields", "outlaw": "Deadeye Canyon",
          "street": "Sovereign Heights"}


def files():
    """The file that counts in every installation."""
    for folder in dict.fromkeys([*places.steam("rocketleague"), *places.epic("Rocket League")]):
        config = folder / "TAGame/Config"
        yield next((f for f in (config / "TAStatsAPI.ini", config / "DefaultStatsAPI.ini") if f.is_file()), None)


class RocketLeague(Tracker):
    def __init__(self):
        super().__init__()
        self.line, self.buffer, self.me = None, "", {}
        self.done = None  # the match that is over but still on screen

    def install(self, on, _port):
        for file in filter(None, files()):
            try:
                have = file.read_bytes()
                # a number somebody else chose stays
                new = RATE.sub(lambda m: m[1] + ((ON if float(m[2]) == 0 else m[2]) if on else (OFF if m[2] == ON else m[2])), have)
                if new != have:
                    file.write_bytes(new)
            except (OSError, ValueError):
                pass  # recorded from opening to closing instead

    def skip(self):
        super().skip()
        self.hang_up()

    def hang_up(self):
        if self.line:
            self.line.close()
        self.line, self.buffer, self.me, self.done = None, "", {}, None

    def read(self):
        if not self.line:
            try:
                self.line = socket.create_connection(("127.0.0.1", PORT), .3)
                self.line.setblocking(False)
            except OSError:
                return None
        try:
            while True:
                new = self.line.recv(1 << 16)
                if not new:
                    raise ConnectionError
                self.buffer += new.decode("utf-8", "replace")
        except BlockingIOError:
            pass
        except OSError:
            self.end(time.time())
            self.hang_up()
            return None
        self.messages()
        return self.running()

    def messages(self):
        """Objects one after another, without anything in between."""
        reader = json.JSONDecoder()
        while (start := self.buffer.find("{")) >= 0:
            try:
                message, end = reader.raw_decode(self.buffer, start)
            except ValueError:  # not complete yet
                self.buffer = self.buffer[start:] if len(self.buffer) < 1 << 20 else ""
                return
            self.buffer = self.buffer[end:]
            data = message.get("Data")
            if isinstance(data, str):  # some versions pack it twice
                try:
                    data = json.loads(data)
                except ValueError:
                    continue
            if isinstance(data, dict):
                self.feed(message.get("Event"), data)
        self.buffer = ""

    def feed(self, event, data):
        now, match = time.time(), data.get("MatchGuid")
        if event == "MatchDestroyed":
            self.end(now)
            self.done = None
            return
        if not match:  # training and free play
            return
        if self.match and not self.match.ended and match != self.match.id:
            self.end(now)
        if match != self.done and (not self.match or self.match.ended) and event != "MatchEnded":
            self.end(now)
            self.match, self.me, self.done = Live(), {}, None
            self.match.id = match
        if not self.match or self.match.id != match:
            return
        if event == "UpdateState":
            game = data.get("Game") or {}
            arena = str(game.get("Arena") or "").lower()
            self.match.mode = self.match.mode or ARENAS.get(arena.split("_")[0], "")
            # the camera follows the own car, in replays and at the end somebody else's
            if game.get("bHasTarget") and not game.get("bReplay") and not game.get("bHasWinner") and match != self.done:
                self.me = game.get("Target") or {}
        elif event == "GoalScored" and not self.match.ended:
            scorer, team = data.get("Scorer") or {}, self.me.get("TeamNum")
            if self.me and scorer.get("Name") == self.me.get("Name"):
                self.match.timeline.append([now, "kill", "Your goal"])
            else:
                side = "" if team is None else ": your team" if scorer.get("TeamNum") == team else ": enemy team"
                self.match.timeline.append([now, "objective", "Goal" + side])
        elif event == "MatchEnded":
            if self.me.get("TeamNum") is not None and data.get("WinnerTeamNum") is not None:
                self.match.result = "win" if data["WinnerTeamNum"] == self.me["TeamNum"] else "loss"
            self.done = match
            self.end(now + AFTER)
