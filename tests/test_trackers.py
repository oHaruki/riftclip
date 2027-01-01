import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from riftclip.engine import Engine
from riftclip.games import cs2, fortnite, riot, session, valorant
from riftclip.store import DEFAULTS


def game(began, length, win, **more):
    return {"gameCreation": began * 1000, "gameDuration": length, "endOfGameResult": "GameComplete",
            "participants": [{"stats": {"win": win, **more}}]}


class League(unittest.TestCase):
    def test_result_by_time(self):
        games = [game(5000, 1200, True), game(3000, 1500, False), game(2000, 90, True, gameEndedInEarlySurrender=True)]
        self.assertEqual([riot.league_result(games, t) for t in (5010, 3009, 2010, 4800)], ["win", "loss", "", None])
        self.assertIsNone(riot.league_result(None, 5010))

    def test_fills_old_matches(self):
        clip = {"kind": "match", "game": "lol", "result": "", "champion": "Jinx", "mode": "ARAM", "kda": "1/2/3", "title": "Jinx ARAM 1/2/3"}
        clips = [{**clip, "id": "a", "created": 5010, "state": "ready"}, {**clip, "id": "b", "created": 3009, "state": "online"},
                 {**clip, "id": "c", "created": 9000, "state": "online"}]
        store = mock.Mock(clips=lambda: clips)
        engine = Engine(store)
        with mock.patch.object(riot, "league_games", lambda _: [game(5000, 1200, True), game(3000, 1500, False)]):
            engine._fill_results("lock")
        self.assertEqual(store.update.call_args_list, [mock.call("a", result="win", title="Jinx ARAM Victory 1/2/3"), mock.call("b", result="loss")])
        self.assertEqual(engine.asked, {("c", "lock")})


class Counter(unittest.TestCase):
    def state(self, phase=None, ct=0, t=0, team="CT", stats=(0, 0, 0), who="1", name="de_mirage", mode="competitive"):
        data = {"provider": {"steamid": "1"}, "player": {"steamid": who, "team": team, "match_stats": dict(zip(("kills", "deaths", "assists"), stats))}}
        return {**data, "map": {"name": name, "mode": mode, "phase": phase, "team_ct": {"score": ct}, "team_t": {"score": t}}} if phase else data

    def test_match(self):
        c = cs2.CS2()
        self.assertIsNone(c.read())  # never heard of the game
        c.feed(self.state())
        self.assertIs(c.read(), False)
        c.feed(self.state("warmup"))
        self.assertIs(c.read(), False)
        c.feed(self.state("live"))
        self.assertIs(c.read(), True)
        with mock.patch.object(session.win32gui, "IsWindow", lambda _: True):
            m = session.Match(DEFAULTS, "cs2", 1, c)
            c.feed(self.state("live", stats=(2, 0, 0)))
            c.feed(self.state("live", stats=(30, 30, 30), who="2"))  # spectating
            c.feed(self.state("intermission", 6, 6, stats=(2, 1, 0)))
            self.assertEqual(m.poll(), [])
            c.feed(self.state("gameover", 7, 13, team="T", stats=(2, 1, 0)))
            self.assertEqual(m.poll(), [])  # the scoreboard
            self.assertGreater(m.until(), time.time())
            c.match.ended = time.time() - 1
            self.assertIsNone(m.poll())
        self.assertEqual([e[1] for e in m.timeline], ["kill", "kill", "death"])
        self.assertEqual((m.info["kda"], m.title(125)), ("2/1/0", "Mirage, Victory, 2:05"))
        c.feed(self.state("gameover", 7, 13))
        self.assertIs(c.read(), False)

    def test_leaving_has_no_result(self):
        c = cs2.CS2()
        c.feed(self.state("live", 3, 5))
        c.feed(self.state())
        self.assertEqual((c.read(), c.match.result), (False, ""))

    def test_next_map(self):
        c = cs2.CS2()
        c.feed(self.state("live", mode="deathmatch"))
        c.feed(self.state("gameover", 1, 2, mode="deathmatch"))
        first = c.match
        c.feed(self.state("live", name="de_dust2"))
        self.assertEqual((first.result, c.match.mode, first is c.match), ("", "Dust II", False))
        self.assertLessEqual(first.ended, time.time())

    def test_file_and_token(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(cs2.CS2, "folders", lambda _: [Path(d)]):
            c, again = cs2.CS2(), cs2.CS2()
            self.assertFalse(c.allowed({"auth": {"token": ""}}))
            c.install(True, 5178)
            again.install(True, 5178)
            self.assertTrue(again.allowed({"auth": {"token": c.token}}))
            self.assertFalse(c.allowed({"auth": {"token": "x"}}) or c.allowed([]) or c.allowed(None))
            c.install(False, 5178)
            self.assertEqual(list(Path(d).iterdir()), [])


class Valo(unittest.TestCase):
    def play(self, *states):
        v, seen = valorant.Valorant(), []
        for s in states:
            v.fetch = lambda s=s: s
            seen.append(v.read())
        return v.match, seen

    def state(self, loop, us=0, them=0, nested=True, queue="competitive", where="/Game/Maps/Triad/Triad"):
        a = {"sessionLoopState": loop, "matchMap": where, "queueId": queue}
        b = {"partyOwnerMatchScoreAllyTeam": us, "partyOwnerMatchScoreEnemyTeam": them}
        return {"matchPresenceData": a, "partyPresenceData": b} if nested else {**a, **b}

    def test_match(self):
        for nested in (True, False):
            s = lambda *a: self.state(*a, nested=nested)
            m, seen = self.play(None, s("MENUS"), s("PREGAME"), s("INGAME"), None, s("INGAME", 12, 9), s("MENUS", 13, 9))
            self.assertEqual(seen, [None, False, False, True, True, True, False])
            self.assertEqual((m.mode, m.result), ("Haven", "win"))

    def test_undecided(self):
        self.assertEqual(self.play(self.state("INGAME", 12, 13), self.state("MENUS"))[0].result, "")  # overtime, then left
        self.assertEqual(self.play(self.state("INGAME", 2, 5, queue="swiftplay"), self.state("MENUS"))[0].result, "loss")
        self.assertEqual(self.play(self.state("INGAME", where="/Game/Maps/Poveglia/Range"))[1], [False])


class Fort(unittest.TestCase):
    LOBBY = "[2025.06.24-00.56.32:781][784]LogLoad: LoadMap: /Game/Maps/Frontend?Name=Player\n"
    SERVER = "[2025.06.24-00.56.52:781][  9]LogLoad: LoadMap: 3.143.36.213:9007/VKEdit/Maps/Ocean?EncryptionToken=x\n"

    def test_log(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(fortnite, "LOG", Path(d) / "a.log") as log:
            f = fortnite.Fortnite()
            self.assertIsNone(f.read())
            log.write_text("Log file open, 1\n" + self.LOBBY + self.SERVER)
            f.skip()
            self.assertIsNone(f.read())  # still the log of the last time
            log.write_text("Log file open, 2\n")
            self.assertIsNone(f.read())
            for line, state in ((self.LOBBY, False), (self.SERVER[:60], False), (self.SERVER[60:], True), ("x\n", True), (self.LOBBY, False)):
                with open(log, "a") as out:
                    out.write(line)
                self.assertIs(f.read(), state)
            self.assertEqual(f.match.ended, 1750726592.781)


class Choice(unittest.TestCase):
    def start(self, game, playing, waited=0):
        """What gets recorded."""
        engine = Engine(mock.Mock(config=DEFAULTS))
        engine._match = mock.Mock()
        engine.opened = (1, time.time() - waited)
        if game in engine.trackers:
            engine.trackers[game] = mock.Mock(read=lambda: playing, match=session.Live(), late=False)
        engine._other(DEFAULTS, game, 1)
        return type(engine._match.call_args[0][1]).__name__ if engine._match.called else None

    def test_match_menu_or_session(self):
        self.assertEqual(self.start("cs2", True), "Match")
        self.assertIsNone(self.start("cs2", False, 500))
        self.assertIsNone(self.start("cs2", None, 5))
        self.assertEqual(self.start("cs2", None, 500), "Session")
        self.assertEqual(self.start("apex", None), "Session")
