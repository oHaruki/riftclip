"""League of Legends: turns Riot's Live Client Data into clip windows. Never touches the game itself."""
import os

import win32gui

MULTI = {2: ("double", "Double kill"), 3: ("triple", "Triple kill"),
         4: ("quadra", "Quadra kill"), 5: ("penta", "Penta kill")}
RANK = {"kill": 1, "ace": 2, "double": 3, "steal": 4, "triple": 5, "quadra": 6, "penta": 7}
OBJECTIVES = {"DragonKill": "Drake", "BaronKill": "Baron", "HeraldKill": "Rift Herald"}
DRAGONS = {"Fire": "Infernal Drake", "Water": "Ocean Drake", "Earth": "Mountain Drake", "Air": "Cloud Drake",
           "Elder": "Elder Dragon", "Hextech": "Hextech Drake", "Chemtech": "Chemtech Drake"}
MAX_CLIP = 90       # seconds
MULTI_REACH = 60    # how far back a multikill may look for its first kill
MODES = {"CLASSIC": "Summoner's Rift", "ARAM": "ARAM", "CHERRY": "Arena", "PRACTICETOOL": "Practice Tool",
         "URF": "URF", "ARURF": "ARURF", "ONEFORALL": "One for All", "NEXUSBLITZ": "Nexus Blitz",
         "SWIFTPLAY": "Swiftplay", "KIWI": "ARAM: Chaos", "TFT": "TFT"}


def find_game():
    return win32gui.FindWindow(os.environ.get("RIFTCLIP_CLASS", "RiotWindowClass"), None)


def bare(name):
    """'Name#TAG' -> 'name'. Kill events carry the name without the tag."""
    return str(name or "").split("#")[0].strip().casefold()


def match_title(info, result):
    outcome = {"win": "Victory", "loss": "Defeat"}.get(result, "")
    return " ".join(x for x in (info["champion"] or "Match", info["mode"], outcome, info["kda"]) if x)


class Highlighter:
    """One instance per match."""
    game, patience, label = "lol", 4, "Full match"

    def __init__(self, config):
        self.config = config
        self.me = None
        self.last_event = -1
        self.first = True
        self.kills = []
        self.open = None
        self.info = {"champion": "", "champion_key": "", "mode": "", "kda": ""}
        self.champions, self.teams = {}, {}
        self.timeline = []  # [wall clock, type, text]
        self.result = ""

    def feed(self, data, now):
        """data = /allgamedata, now = wall clock when it was fetched."""
        active = data.get("activePlayer") or {}
        name = active.get("riotIdGameName") or active.get("riotId") or active.get("summonerName")
        if name:
            self.me = bare(name)
        self._read_info(data, active)
        game_time = float((data.get("gameData") or {}).get("gameTime") or 0)
        done = []
        for event in (data.get("events") or {}).get("Events") or []:
            if event.get("EventID", -1) <= self.last_event:
                continue
            self.last_event = event["EventID"]
            at = now - max(0.0, game_time - float(event.get("EventTime") or 0))
            # joined mid-game: old events have no footage
            if self.first and now - at > 5:
                continue
            self._note(event, at)
            mark = self._mark(event, at)
            if mark:
                closed = self._merge(mark)
                if closed:
                    done.append(closed)
        self.first = False
        return done

    def pressed(self, at):
        pass

    def since(self):
        return 0

    def until(self):
        return float("inf")

    def title(self, _seconds):
        return match_title(self.info, self.result)

    def clip_title(self, clip):
        return f"{clip['label']} with {self.info['champion']}" if self.info["champion"] else clip["label"]

    def _read_info(self, data, active):
        mode = (data.get("gameData") or {}).get("gameMode") or ""
        if mode:
            self.info["mode"] = MODES.get(mode, mode.title())
        full = active.get("riotId") or ""
        players = data.get("allPlayers") or []
        mine = next((p for p in players if full and p.get("riotId") == full), None) or next(
            (p for p in players if self.me and bare(p.get("riotIdGameName") or p.get("summonerName")) == self.me), None)
        for p in players:
            who = bare(p.get("riotIdGameName") or p.get("riotId") or p.get("summonerName"))
            self.champions[who], self.teams[who] = p.get("championName") or "", p.get("team")
        if mine:
            s = mine.get("scores") or {}
            self.info["champion"] = mine.get("championName") or ""
            self.info["champion_key"] = (mine.get("rawChampionName") or "").rsplit("_", 1)[-1]
            self.info["kda"] = f"{s.get('kills', 0)}/{s.get('deaths', 0)}/{s.get('assists', 0)}"

    def _note(self, event, at):
        """Everything worth a marker on the match timeline."""
        kind = event.get("EventName")
        killer, victim = bare(event.get("KillerName")), bare(event.get("VictimName"))
        helpers = [bare(a) for a in event.get("Assisters") or []]
        champ = lambda who: self.champions.get(who) or "an enemy"
        if kind == "GameEnd":
            self.result = {"win": "win", "lose": "loss"}.get(str(event.get("Result")).lower(), "")
        elif not self.me:
            return
        elif kind == "ChampionKill":
            if killer == self.me:
                self.timeline.append([at, "kill", f"Kill: {champ(victim)}"])
            elif victim == self.me:
                self.timeline.append([at, "death", f"Died to {self.champions.get(killer) or 'a tower or monster'}"])
            elif self.me in helpers:
                self.timeline.append([at, "assist", f"Assist: {champ(victim)}"])
        elif kind == "Multikill" and killer == self.me and event.get("KillStreak") in MULTI:
            # the last kill and the multikill are the same moment
            victim_of = ""
            if self.timeline and self.timeline[-1][1] in ("kill", "multi") and at - self.timeline[-1][0] < 1:
                victim_of = ": " + self.timeline.pop()[2].split(": ")[-1]
            self.timeline.append([at, "multi", MULTI[event["KillStreak"]][1] + victim_of])
        elif kind in OBJECTIVES:
            team = self.teams.get(killer)
            side = "" if not team else ": your team" if team == self.teams.get(self.me) else ": enemy team"
            name = DRAGONS.get(event.get("DragonType")) if kind == "DragonKill" else None
            self.timeline.append([at, "objective", (name or OBJECTIVES[kind]) + side])

    def _mark(self, event, at):
        kind = event.get("EventName")
        killer = bare(event.get("KillerName") or event.get("Acer"))
        if not self.me or killer != self.me:
            return None
        on = self.config["triggers"]
        begin = at
        if kind == "ChampionKill":
            self.kills.append(at)
            key, label = "kill", "Kill"
        elif kind == "Multikill":
            streak = min(5, int(event.get("KillStreak") or 0))
            if streak not in MULTI:
                return None
            key, label = MULTI[streak]
            recent = [k for k in self.kills[-streak:] if at - k <= MULTI_REACH]
            begin = min(recent, default=at)
        elif kind in ("DragonKill", "BaronKill", "HeraldKill") and str(event.get("Stolen")).lower() == "true":
            what = {"DragonKill": "Drake", "BaronKill": "Baron", "HeraldKill": "Rift Herald"}[kind]
            key, label = "steal", f"{what} steal"
        elif kind == "Ace":
            key, label = "ace", "Ace"
        else:
            return None
        if not on.get(key):
            return None
        return {"kind": key, "label": label, "anchor": at,
                "start": begin - self.config["seconds_before"], "end": at + self.config["seconds_after"]}

    def _merge(self, mark):
        current = self.open
        if current is None:
            self.open = mark
            return None
        start, end = min(current["start"], mark["start"]), max(current["end"], mark["end"])
        if mark["start"] > current["end"] or end - start > MAX_CLIP:
            self.open = mark
            return current
        best = mark if RANK[mark["kind"]] >= RANK[current["kind"]] else current
        self.open = {**best, "start": start, "end": end}
        return None

    def due(self, now, force=False):
        """The open clip once nothing can extend it any more."""
        if not self.open:
            return None
        # the next step of a multikill can come 10 s later, a penta up to 30 s after the quadra
        hold = {"penta": 0, "quadra": 30}.get(self.open["kind"], 10)
        if force or now >= max(self.open["end"] + 1.5, self.open["anchor"] + hold + 1.5):
            clip, self.open = self.open, None
            return clip
        return None
