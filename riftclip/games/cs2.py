"""Counter-Strike 2: the game reports the match to riftclip by itself (Valve's Game State Integration).

It only does so when a small file in its cfg folder asks for it, and it reads that file when it starts.
"""
import re
import time

from . import places
from .reporter import Reporter
from .session import Live

FILE = "gamestate_integration_riftclip.cfg"
AFTER = 10    # seconds of the scoreboard that are kept
NO_TEAMS = ("deathmatch", "gungameprogressive", "training", "custom")
MAPS = {"de_dust2": "Dust II"}
CFG = '''"riftclip"
{
    "uri"        "http://127.0.0.1:%d/gsi/cs2"
    "timeout"    "5.0"
    "buffer"     "0.1"
    "throttle"   "0.5"
    "heartbeat"  "10.0"
    "auth"
    {
        "token"  "%s"
    }
    "data"
    {
        "provider"            "1"
        "map"                 "1"
        "player_id"           "1"
        "player_match_stats"  "1"
    }
}
'''


def map_name(name):
    name = str(name or "").rsplit("/", 1)[-1]
    return MAPS.get(name) or re.sub(r"^(de|cs|ar|gg|dm|aim)_", "", name).replace("_", " ").title()


class CS2(Reporter):
    FILE, CFG = FILE, CFG

    def folders(self):
        """The cfg folder of every installed CS2, usually one."""
        games = [g / "game" for g in places.steam("Counter-Strike Global Offensive")]
        return [g / "csgo/cfg" for g in games if (g / "bin/win64/cs2.exe").is_file() and (g / "csgo/cfg").is_dir()]

    def feed(self, data):
        with self.lock:
            now = self.heard = time.time()
            level = data.get("map") or {}
            phase, name = level.get("phase"), level.get("name")
            if self.match and not self.match.ended and (phase in (None, "warmup") or name != self.match.level):
                self.end(now)
            if phase in ("live", "intermission") and (not self.match or self.match.ended):
                self.end(now)  # cuts the scoreboard of the match before
                self.match = Live(map_name(name))
                self.match.level, self.match.team, self.match.stats = name, None, None
            if not self.match or self.match.ended or phase not in ("live", "intermission", "gameover"):
                return
            self.player(data, now)
            if phase == "gameover":
                if level.get("mode") not in NO_TEAMS:
                    self.decide(level)
                self.end(now + AFTER)

    def player(self, data, now):
        player = data.get("player") or {}
        me = (data.get("provider") or {}).get("steamid")
        if not me or player.get("steamid") != me:
            return  # dead and watching somebody else
        self.match.team = player.get("team") or self.match.team
        self.count(player.get("match_stats") or {}, now)

    def decide(self, level):
        ct, t = ((level.get(k) or {}).get("score") for k in ("team_ct", "team_t"))
        if self.match.team in ("CT", "T") and isinstance(ct, int) and isinstance(t, int) and ct != t:
            self.match.result = "win" if (ct > t) == (self.match.team == "CT") else "loss"
