"""Games that answer questions about themselves on this PC: StarCraft II and War Thunder."""
import time

import requests

from .session import Live, Tracker

_http = requests.Session()
_http.trust_env = False
RACES = {"Terr": "Terran", "Zerg": "Zerg", "Prot": "Protoss"}


def ask(url):
    try:
        r = _http.get(url, timeout=(.3, 1))
        return r.json() if r.ok else None
    except (requests.RequestException, ValueError):
        return None


class StarCraft(Tracker):
    """Blizzard's client API: no menu is open while a match runs."""
    URL = "http://127.0.0.1:6119"

    def read(self):
        screens = (ask(f"{self.URL}/ui") or {}).get("activeScreens")
        game = ask(f"{self.URL}/game") if screens is not None else None
        if not isinstance(game, dict):
            return True if self.running() else None
        playing = not screens and not game.get("isReplay")
        players = [p for p in game.get("players") or [] if isinstance(p, dict)]
        if playing and not self.running() and players and all(p.get("result") == "Undecided" for p in players):
            races = [RACES.get(p.get("race"), "Random") for p in players]
            self.match = Live(" vs ".join(races) if len(races) == 2 else "")
        elif self.running() and not playing:
            people = [p for p in players if p.get("type") == "user"]
            if len(people) == 1:  # against the computer; otherwise nothing tells which one is you
                self.match.result = {"Victory": "win", "Defeat": "loss"}.get(people[0].get("result"), "")
            self.end(time.time())
        return self.running()


class WarThunder(Tracker):
    """The map for a second screen that the game offers: it is only valid in a battle."""
    URL = "http://127.0.0.1:8111"
    GRACE = 10  # seconds without a map before the battle counts as over

    def __init__(self):
        super().__init__()
        self.seen = 0

    def read(self):
        now, level = time.time(), ask(f"{self.URL}/map_info.json")
        if level is None and not self.running():
            return None
        if level and level.get("valid"):
            # a test drive has a map but nothing to win
            if self.running() or (ask(f"{self.URL}/mission.json") or {}).get("objectives"):
                self.seen = now
                if not self.running():
                    self.match = Live()
        if self.running() and now - self.seen > self.GRACE:
            self.end(self.seen + 2)
        return self.running()
