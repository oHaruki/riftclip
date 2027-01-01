"""Valorant: the Riot Client tells whether a match is running, on which map and the score."""
import base64
import json
import time

from . import riot
from .session import Live, Tracker

MAPS = {"Duality": "Bind", "Bonsai": "Split", "Triad": "Haven", "Port": "Icebox", "Foxtrot": "Breeze", "Canyon": "Fracture",
        "Pitt": "Pearl", "Jam": "Lotus", "Juliett": "Sunset", "Infinity": "Abyss", "Rook": "Corrode", "HURM_Alley": "District",
        "HURM_Bowl": "Kasbah", "HURM_Helix": "Drift", "HURM_HighTide": "Glitch", "HURM_Yard": "Piazza"}
# queue: (rounds or kills to win, lead needed); the last score is only a result once it decides the match
GOAL = {"competitive": (13, 2), "premier": (13, 2), "unrated": (13, 1), "swiftplay": (5, 1), "spikerush": (4, 1), "hurm": (100, 1)}


def value(state, name):
    """Riot moves these fields between the top level and two groups."""
    for part in (state, state.get("matchPresenceData"), state.get("partyPresenceData")):
        if isinstance(part, dict) and part.get(name) is not None:
            return part[name]
    return None


class Valorant(Tracker):
    def __init__(self):
        super().__init__()
        self.lock = self.me = None

    def fetch(self):
        """What the Riot Client says about this player, or None."""
        lock = riot.read_lock(riot.CLIENT)
        if not lock:
            return None
        if lock != self.lock or not self.me:
            self.lock, self.me = lock, (riot.get(lock, "/chat/v1/session") or {}).get("puuid")
        for p in (riot.get(lock, "/chat/v4/presences") or {}).get("presences") or []:
            if self.me and p.get("puuid") == self.me and p.get("product") == "valorant":
                try:
                    return json.loads(base64.b64decode(p.get("private") or ""))
                except ValueError:
                    return None
        return None

    def read(self):
        state = self.fetch()
        loop = value(state, "sessionLoopState") if state else None
        if not loop:
            return True if self.running() else None
        level = str(value(state, "matchMap") or "")
        where = level.rsplit("/", 1)[-1]
        training = value(state, "provisioningFlow") == "ShootingRange" or "/Poveglia/" in level
        if loop == "INGAME" and not training:
            if not self.running():
                self.match = Live(MAPS.get(where, where))
                self.match.queue = value(state, "queueId")
            self.score(state)
        elif self.running():
            if value(state, "queueId") == self.match.queue:
                self.score(state)  # the last round may only show up together with the menu
            self.end(time.time())
        return self.running()

    def score(self, state):
        us, them = (value(state, f"partyOwnerMatchScore{t}Team") for t in ("Ally", "Enemy"))
        goal, lead = GOAL.get(self.match.queue, (0, 0))
        if goal and isinstance(us, int) and isinstance(them, int) and max(us, them) >= goal and abs(us - them) >= lead:
            self.match.result = "win" if us > them else "loss"
