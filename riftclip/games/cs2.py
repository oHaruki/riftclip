"""Counter-Strike 2: the game reports the match to riftclip by itself (Valve's Game State Integration).

It only does so when a small file in its cfg folder asks for it, and it reads that file when it starts.
"""
import hmac
import re
import secrets
import threading
import time
import winreg
from pathlib import Path

from .session import Live, Tracker

FILE = "gamestate_integration_riftclip.cfg"
SILENCE = 35  # seconds; the game reports at least every 10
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


def folders():
    """The cfg folders of every installed CS2, usually one."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as key:
            steam = Path(winreg.QueryValueEx(key, "SteamPath")[0])
        listed = re.findall(r'"path"\s+"(.+?)"', (steam / "steamapps/libraryfolders.vdf").read_text("utf-8"))
    except OSError:
        return []
    games = {Path(p.replace("\\\\", "\\")) / "steamapps/common/Counter-Strike Global Offensive/game" for p in listed}
    return [g / "csgo/cfg" for g in games if (g / "bin/win64/cs2.exe").is_file() and (g / "csgo/cfg").is_dir()]


def map_name(name):
    name = str(name or "").rsplit("/", 1)[-1]
    return MAPS.get(name) or re.sub(r"^(de|cs|ar|gg|dm|aim)_", "", name).replace("_", " ").title()


class CS2(Tracker):
    def __init__(self):
        super().__init__()
        self.token, self.heard, self.lock = "", 0, threading.Lock()

    def install(self, on, port):
        """Puts the file there, or takes it away when the game is switched off."""
        for folder in folders():
            file = folder / FILE
            try:
                if not on:
                    file.unlink(missing_ok=True)
                    continue
                have = file.read_text("utf-8") if file.exists() else ""
                known = re.search(r'"token"\s+"(\w+)"', have)
                self.token = self.token or (known[1] if known else secrets.token_hex(16))
                if have != (want := CFG % (port, self.token)):
                    file.write_text(want, "utf-8")
            except OSError:
                pass  # recorded from opening to closing instead

    def allowed(self, data):
        sent = (data.get("auth") or {}).get("token") if isinstance(data, dict) else None
        return bool(self.token) and isinstance(sent, str) and hmac.compare_digest(sent.encode(), self.token.encode())

    def skip(self):
        super().skip()
        self.heard = 0

    def read(self):
        if time.time() - self.heard > SILENCE:
            return None
        return self.running()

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
        player, live = data.get("player") or {}, self.match
        me = (data.get("provider") or {}).get("steamid")
        if not me or player.get("steamid") != me:
            return  # dead and watching somebody else
        live.team = player.get("team") or live.team
        stats = player.get("match_stats") or {}
        if not all(isinstance(stats.get(k), int) for k in ("kills", "deaths", "assists")):
            return
        new = [stats[k] for k in ("kills", "deaths", "assists")]
        for before, after, kind, text in zip(live.stats or new, new, ("kill", "death", "assist"), ("Kill", "Death", "Assist")):
            live.timeline += [[now, kind, text] for _ in range(after - before)]
        live.stats, live.kda = new, "/".join(map(str, new))

    def decide(self, level):
        ct, t = ((level.get(k) or {}).get("score") for k in ("team_ct", "team_t"))
        if self.match.team in ("CT", "T") and isinstance(ct, int) and isinstance(t, int) and ct != t:
            self.match.result = "win" if (ct > t) == (self.match.team == "CT") else "loss"
