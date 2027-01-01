"""Dota 2 reports the match like Counter-Strike, but only when it is started with -gamestateintegration."""
import time

from . import places
from .reporter import Reporter
from .session import Live

AFTER = 10  # seconds of the end screen that are kept
STATE = "DOTA_GAMERULES_STATE_"
PLAYING = ("HERO_SELECTION", "PLAYER_DRAFT", "STRATEGY_TIME", "TEAM_SHOWCASE", "WAIT_FOR_MAP_TO_LOAD", "PRE_GAME", "GAME_IN_PROGRESS")
# the name inside the game where it is not the one players know
HEROES = {"antimage": "Anti-Mage", "abyssal_underlord": "Underlord", "doom_bringer": "Doom", "furion": "Nature's Prophet",
          "keeper_of_the_light": "Keeper of the Light", "life_stealer": "Lifestealer", "magnataur": "Magnus", "necrolyte": "Necrophos",
          "nevermore": "Shadow Fiend", "obsidian_destroyer": "Outworld Destroyer", "queenofpain": "Queen of Pain", "rattletrap": "Clockwerk",
          "shredder": "Timbersaw", "skeleton_king": "Wraith King", "treant": "Treant Protector", "vengefulspirit": "Vengeful Spirit",
          "windrunner": "Windranger", "wisp": "Io", "zuus": "Zeus", "centaur": "Centaur Warrunner"}


def hero_name(name):
    name = str(name or "").removeprefix("npc_dota_hero_")
    return HEROES.get(name) or name.replace("_", " ").title()


class Dota(Reporter):
    FILE = "gamestate_integration_riftclip.cfg"
    CFG = '''"riftclip"
{
    "uri"        "http://127.0.0.1:%d/gsi/dota2"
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
        "provider"  "1"
        "map"       "1"
        "player"    "1"
        "hero"      "1"
    }
}
'''

    def folders(self):
        return [g / "game/dota/cfg/gamestate_integration" for g in places.steam("dota 2 beta") if (g / "game/dota/cfg").is_dir()]

    def feed(self, data):
        with self.lock:
            now = self.heard = time.time()
            level, player = data.get("map") or {}, data.get("player") or {}
            phase, match = str(level.get("game_state") or "").removeprefix(STATE), level.get("matchid")
            if self.match and (not phase or match != self.match.id):
                self.end(now)
            # watching somebody else's match there is no player of its own
            if phase in PLAYING and "steamid" in player and (not self.match or self.match.ended):
                self.end(now)
                self.match = Live()
                self.match.id, self.match.stats = match, None
            if not self.match or self.match.ended:
                return
            self.match.mode = hero_name((data.get("hero") or {}).get("name")) or self.match.mode
            self.count(player, now)
            if phase == "POST_GAME":
                won, team = level.get("win_team"), player.get("team_name")
                if won in ("radiant", "dire") and team in ("radiant", "dire"):
                    self.match.result = "win" if won == team else "loss"
                self.end(now + AFTER)
