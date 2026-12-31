import unittest

from riftclip.games.league import Highlighter
from riftclip.store import DEFAULTS, clean_config

T0 = 1_000_000.0


def play(events, until, config=DEFAULTS):
    """Runs a match second by second, returns the clips in order."""
    high, out = Highlighter(config), []
    for t in range(0, until):
        seen = [{"EventID": i, **e} for i, e in enumerate(events) if e["EventTime"] <= t]
        out += high.feed({"activePlayer": {"riotId": "Me#EUW", "riotIdGameName": "Me"},
                          "allPlayers": [{"riotId": "Me#EUW", "championName": "Jinx", "scores": {"kills": 3},
                                          "rawChampionName": "game_character_displayname_Jinx"}],
                          "gameData": {"gameTime": t, "gameMode": "ARAM"}, "events": {"Events": seen}}, T0 + t)
        clip = high.due(T0 + t)
        out += [clip] if clip else []
    return high, out


def kill(t, who="Me"):
    return {"EventName": "ChampionKill", "EventTime": t, "KillerName": who, "VictimName": "X"}


def multi(t, n, who="Me"):
    return {"EventName": "Multikill", "EventTime": t, "KillerName": who, "KillStreak": n}


class Highlights(unittest.TestCase):
    def test_penta_is_one_clip_from_first_kill(self):
        ev = [kill(100), kill(108), multi(108, 2), kill(116), multi(116, 3), kill(125), multi(125, 4), kill(150), multi(150, 5)]
        high, clips = play(ev, 200)
        self.assertEqual([c["label"] for c in clips], ["Penta kill"])
        self.assertEqual((clips[0]["start"], clips[0]["end"]), (T0 + 88, T0 + 155))
        self.assertEqual(high.info, {"champion": "Jinx", "champion_key": "Jinx", "mode": "ARAM", "kda": "3/0/0"})

    def test_others_and_single_kills_are_ignored(self):
        self.assertEqual(play([kill(50), kill(60, "You"), multi(61, 5, "You")], 120)[1], [])

    def test_single_kills_when_enabled(self):
        cfg = clean_config({"triggers": {"kill": True}}, DEFAULTS)
        self.assertEqual(len(play([kill(50), kill(100)], 150, cfg)[1]), 2)

    def test_steal(self):
        ev = [{"EventName": "BaronKill", "EventTime": 50, "KillerName": "Me", "Stolen": "True"},
              {"EventName": "DragonKill", "EventTime": 90, "KillerName": "Me", "Stolen": "False"}]
        self.assertEqual([c["label"] for c in play(ev, 150)[1]], ["Baron steal"])

    def test_joining_late_skips_old_events(self):
        high = Highlighter(DEFAULTS)
        ev = [{"EventID": 0, **kill(10)}, {"EventID": 1, **multi(11, 2)}]
        high.feed({"activePlayer": {"riotId": "Me#1"}, "gameData": {"gameTime": 500}, "events": {"Events": ev}}, T0)
        self.assertIsNone(high.open)
