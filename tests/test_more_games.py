import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from riftclip.engine import Engine
from riftclip.games import OTHERS, dota, local, logs, places, replays, rocketleague, session
from riftclip.store import DEFAULTS


class Files(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def swap(self, target, name, value):
        patch = mock.patch.object(target, name, value)
        patch.start()
        self.addCleanup(patch.stop)

    def follow(self, tracker, *steps):
        """Lines that are written, and what the tracker says after each."""
        log = self.folder / "game.log"
        log.touch()
        self.swap(type(tracker), "file", lambda _: log)
        for text, playing in steps:
            with open(log, "a") as f:
                f.write(text + "\n")
            self.assertIs(tracker.read(), playing, text)
        return tracker.match


class Tail(Files):
    def test_follows_a_log(self):
        log, tail = self.folder / "a.log", places.Tail()
        self.assertEqual(tail.read(None), [])
        log.write_bytes(b"old\n")
        tail.skip(log)
        with open(log, "ab") as f:
            f.write(b"one\ntw")
        self.assertEqual(tail.read(log), [b"one"])
        with open(log, "ab") as f:
            f.write(b"o\n")
        self.assertEqual(tail.read(log), [b"two"])
        log.write_bytes(b"new\n")  # written anew
        self.assertEqual(tail.read(log), [b"new"])
        with mock.patch.object(places, "MOST", 6):
            self.assertEqual(places.Tail().read(log), [b"new"])
            log.write_bytes(b"far too much\nlast\n")
            self.assertEqual(places.Tail().read(log)[-1], b"last")


class Logs(Files):
    def test_deadlock(self):
        deadlock = logs.Deadlock()
        self.assertIsNone(self.follow(deadlock))
        self.assertIsNone(deadlock.read())  # without -condebug nothing is written
        self.follow(deadlock, ('08/30 16:20:07 [Client] Map: "dl_hideout"', False), ("[Server] ChangeGameState: GameInProgress (7)", False),
                    ('[Client] Map: "dl_midtown"', False), ("[Client] OnGameStateChanged: MatchIntro (4)", True),
                    ("[Client] OnGameStateChanged: GameInProgress (7)", True), ("[Client] OnGameStateChanged: PostGame (8)", True))
        self.assertGreater(deadlock.match.ended, time.time())
        first = deadlock.match
        self.follow(deadlock, ('[Client] Map: "dl_hideout"', False), ("Playing Broadcast", False), ("OnGameStateChanged: GameInProgress (7)", False))
        self.assertIs(deadlock.match, first)

    def test_hearthstone(self):
        power, other = "D 20:15:01.12 GameState.DebugPrintPower() - ", "D 20:15:01.12 PowerTaskList.DebugPrintPower() - "
        game = "D 20:15:01.12 GameState.DebugPrintGame() - "
        match = self.follow(logs.Hearthstone(), (other + "CREATE_GAME", False), (power + "CREATE_GAME", True),
                            (power + "    Player EntityID=2 PlayerID=1 GameAccountId=[hi=144 lo=22]", True),
                            (power + "    Player EntityID=3 PlayerID=2 GameAccountId=[hi=144 lo=23]", True),
                            (game + "PlayerID=1, PlayerName=Me#1234", True), (game + "PlayerID=2, PlayerName=UNKNOWN HUMAN PLAYER", True),
                            (power + "TAG_CHANGE Entity=Foe#1 tag=PLAYSTATE value=LOST ", True),
                            (power + "TAG_CHANGE Entity=Me#1234 tag=PLAYSTATE value=WON ", True),
                            (power + "TAG_CHANGE Entity=GameEntity tag=STATE value=COMPLETE ", True))
        self.assertEqual(match.result, "win")
        self.assertGreater(match.ended, time.time())

    def test_hearthstone_files(self):
        config, limit = self.folder / "a/log.config", self.folder / "client.config"
        self.swap(logs.Hearthstone, "CONFIG", config)
        self.swap(logs.Hearthstone, "folder", lambda _: self.folder)
        limit.write_text("[Other]\nx=1\n")
        h = logs.Hearthstone()
        h.install(True, 0), h.install(True, 0)
        self.assertEqual(config.read_text(), h.POWER)
        self.assertEqual(limit.read_text(), "[Other]\nx=1\n\n" + h.LIMIT)
        h.install(False, 0)
        self.assertEqual((config.exists(), limit.exists()), (False, True))

    def test_warcraft(self):
        at, wow = "12/31/2026 20:08:12.3451  ", logs.Warcraft()
        raid = self.follow(wow, (at + 'SPELL_DAMAGE,Player-1,"ENCOUNTER"', False), (at + 'ENCOUNTER_START,2902,"Ulgrok, the Big",16,20,2657', True),
                           (at + 'ENCOUNTER_END,2902,"Ulgrok, the Big",16,20,1,215000', True))
        self.assertEqual((raid.mode, raid.result), ("Ulgrok, the Big", "win"))
        key = self.follow(wow, (at + 'CHALLENGE_MODE_START,"The Stonevault",2652,501,12,[9,10]', True),
                          (at + 'ENCOUNTER_START,2854,"E.D.N.A",8,5,2652', True), (at + 'ENCOUNTER_END,2854,"E.D.N.A",8,5,0,90000', True),
                          (at + "CHALLENGE_MODE_END,2652,0,12,2000000,0,0", True))
        self.assertLessEqual(raid.ended, time.time())
        self.assertEqual((key.mode, key.result, [e[2] for e in key.timeline]), ("The Stonevault +12", "loss", ["E.D.N.A wipe"]))
        arena = self.follow(wow, (at + "ARENA_MATCH_START,1134,34,2v2,0", True), (at + "ARENA_MATCH_END,0,120,1500,1500", True))
        self.assertEqual((arena.mode, arena.result), ("2v2", "win"))
        shuffle = self.follow(wow, (at + "ARENA_MATCH_START,1134,34,Rated Solo Shuffle,0", True), (at + "ARENA_MATCH_START,1134,34,Rated Solo Shuffle,1", True))
        self.assertIs(wow.match, shuffle)
        wow.active -= wow.SILENCE + 1
        self.assertIs(wow.read(), False)

    def test_roblox(self):
        join = "2026-11-02T17:42:46.818Z,150.818680,6c64,6 [FLog::Output] ! Joining game '6f339508' place 1 at 10.206.14.225"
        self.follow(logs.Roblox(), ("x", False), (join, True), ("x [FLog::Network] Time to disconnect replication data: 0.65", False), (join, True),
                    ("x [FLog::SingleSurfaceApp] leaveUGCGameInternal", False))


class Replays(Files):
    def test_growing_file(self):
        tanks, file = replays.Tanks(), self.folder / "replays/temp.wotreplay"
        self.swap(places, "wargaming", lambda *_: [])
        self.assertIsNone(tanks.read())
        self.swap(places, "wargaming", lambda *_: [self.folder])
        file.parent.mkdir()
        file.write_bytes(b"left from the last battle")
        self.assertIs(tanks.read(), False)
        self.assertIs(tanks.read(), False)
        with open(file, "wb") as f:  # the game keeps it open
            f.write(b"x")
            f.flush()
            self.assertIs(tanks.read(), False)
            f.write(b"xx")
            f.flush()
            self.assertIs(tanks.read(), True)
        self.assertIs(tanks.read(), True)
        tanks.grown -= tanks.QUIET + 1
        self.assertIs(tanks.read(), False)
        self.assertAlmostEqual(tanks.match.ended, tanks.grown + tanks.AFTER)

    def test_siege_survives_the_break_between_rounds(self):
        siege, scratch = replays.Siege(), self.folder / "DissectTmp"
        self.swap(places, "steam", lambda _: [self.folder])
        self.swap(places, "registry", lambda *_: "")
        self.assertIs(siege.read(), False)
        scratch.mkdir()
        for name in ("P1_0_StreamInfo.tmprec", "P1_1_StreamInfo.tmprec"):
            file = scratch / name
            file.write_bytes(b"a")
            siege.read()
            file.write_bytes(b"ab")
            self.assertIs(siege.read(), True)
            match = siege.match
            file.unlink()
            siege.grown -= 100
            self.assertIs(siege.read(), True)
        self.assertIs(siege.match, match)

    def test_warships(self):
        ships, file = replays.Warships(), self.folder / "replays/tempArenaInfo.json"
        self.swap(places, "wargaming", lambda *_: [self.folder])
        self.assertIs(ships.read(), False)
        file.parent.mkdir()
        file.write_text('{"gameType": "RandomBattle"}')
        self.assertIs(ships.read(), True)
        self.assertEqual(ships.match.mode, "Random Battle")
        os.utime(file, (time.time() - 4000,) * 2)  # left behind
        self.assertIs(replays.Warships().read(), False)
        file.unlink()
        self.assertIs(ships.read(), False)

    def replay(self, name, **info):
        folder = self.folder / name
        folder.mkdir(exist_ok=True)
        (folder / "PUBG.replayinfo").write_bytes(b"\x7b\x01\0\0"[1:] + json.dumps(info).encode() + b"\0")

    def test_pubg_is_cut_afterwards(self):
        self.swap(replays, "DEMOS", self.folder)
        self.swap(session.win32gui, "IsWindow", lambda _: True)
        self.replay("old", Timestamp=1, LengthInMS=1)
        pubg = replays.Pubg()
        late = session.Late(DEFAULTS, "pubg", 1, pubg)
        self.assertEqual((late.poll(), late.since()), ([], 0))
        self.replay("new", Timestamp=5_000_000, LengthInMS=0, bIsLive=True, MapName="Baltic_Main")
        self.assertEqual(late.poll(), [])
        self.replay("new", Timestamp=5_000_000, LengthInMS=60_000, bIsLive=False, MapName="Baltic_Main")
        self.assertIsNone(late.poll())
        self.assertEqual((late.since(), late.until(), late.title(60), late.label), (5000, 5065, "Erangel, 1:00", "Full match"))
        self.assertEqual(session.Late(DEFAULTS, "pubg", 1, pubg).since(), float("inf"))  # menus after it


class Reports(Files):
    def test_dota(self):
        d = dota.Dota()

        def feed(state=None, kills=0, **more):
            level = {"matchid": "7", "game_state": "DOTA_GAMERULES_STATE_" + state, **more} if state else {}
            d.feed({"map": level, "hero": {"name": "npc_dota_hero_nevermore"},
                    "player": {"steamid": "1", "team_name": "radiant", "kills": kills, "deaths": 0, "assists": 0}})
            return d.read()
        self.assertIsNone(d.read())
        self.assertEqual([feed(), feed("WAIT_FOR_PLAYERS_TO_LOAD"), feed("HERO_SELECTION"), feed("GAME_IN_PROGRESS", 2)], [False, False, True, True])
        self.assertIs(feed("POST_GAME", 2, win_team="radiant"), True)
        self.assertEqual((d.match.mode, d.match.kda, d.match.result, len(d.match.timeline)), ("Shadow Fiend", "2/0/0", "win", 2))
        self.assertIs(feed(), False)
        d = dota.Dota()
        d.feed({"map": {"matchid": "8", "game_state": "DOTA_GAMERULES_STATE_GAME_IN_PROGRESS"}, "player": {"team2": {}}})
        self.assertIs(d.read(), False)  # watching

    def test_rocket_league(self):
        game, line = rocketleague.RocketLeague(), mock.Mock()
        me, foe = {"Name": "Me", "TeamNum": 0}, {"Name": "Foe", "TeamNum": 1}
        state = {"Game": {"Arena": "EuroStadium_Night_P", "bHasTarget": True, "Target": me}}

        def send(*messages, twice=False, cut=None):
            raw = "".join(json.dumps({"Event": e, "Data": json.dumps(d) if twice else d}) for e, d in messages).encode()
            line.recv.side_effect = [raw[:cut], BlockingIOError] + ([raw[cut:], BlockingIOError] if cut else [])
            return game.read()
        self.swap(rocketleague.socket, "create_connection", lambda *_: line)
        self.assertIs(send(("UpdateState", {"Game": state["Game"]})), False)  # free play
        self.assertIs(send(("MatchCreated", {"MatchGuid": "A"}), ("UpdateState", {"MatchGuid": "A", **state})), True)
        send(("GoalScored", {"MatchGuid": "A", "Scorer": me}), cut=20)
        self.assertEqual(game.match.timeline, [])
        game.read()
        send(("GoalScored", {"MatchGuid": "A", "Scorer": foe}), twice=True)
        self.assertEqual([e[2] for e in game.match.timeline], ["Your goal", "Goal: enemy team"])
        self.assertIs(send(("MatchEnded", {"MatchGuid": "A", "WinnerTeamNum": 0}), ("UpdateState", {"MatchGuid": "A", **state})), True)
        first = game.match
        self.assertEqual((first.mode, first.result), ("Mannfield", "win"))
        self.assertIs(send(("MatchDestroyed", {"MatchGuid": "A"})), False)
        self.assertIs(send(("MatchCreated", {"MatchGuid": "B"})), True)
        line.recv.side_effect = [b""]
        self.assertIsNone(game.read())

    def test_rocket_league_file(self):
        file = self.folder / "DefaultStatsAPI.ini"
        self.swap(rocketleague, "files", lambda: [file, None])
        for before, on, off in ((b"0", b"2", b"0"), (b"0.0", b"2", b"0"), (b"30", b"30", b"30")):
            file.write_bytes(b"[TAGame.MatchStatsExporter_TA]\r\nPort=49123\r\nPacketSendRate=" + before + b"\r\n")
            rocketleague.RocketLeague().install(True, 0)
            self.assertIn(b"PacketSendRate=" + on + b"\r\n", file.read_bytes())
            rocketleague.RocketLeague().install(False, 0)
            self.assertIn(b"PacketSendRate=" + off + b"\r\n", file.read_bytes())

    def answers(self, tracker, **pages):
        self.swap(local, "ask", lambda url: pages.get(url.rsplit("/", 1)[1].removesuffix(".json")))
        return tracker.read()

    def test_starcraft(self):
        def players(*results):
            return {"isReplay": False, "players": [{"type": t, "race": r, "result": x} for t, r, x in zip(("user", "computer"), ("Terr", "Zerg"), results)]}
        sc = local.StarCraft()
        self.assertIsNone(self.answers(sc))
        self.assertIs(self.answers(sc, ui={"activeScreens": ["ScreenHome"]}, game=players("Victory", "Defeat")), False)
        self.assertIs(self.answers(sc, ui={"activeScreens": []}, game={**players("Undecided", "Undecided"), "isReplay": True}), False)
        self.assertIs(self.answers(sc, ui={"activeScreens": []}, game=players("Undecided", "Undecided")), True)
        self.assertIs(self.answers(sc), True)
        self.assertIs(self.answers(sc, ui={"activeScreens": ["ScreenScore"]}, game=players("Victory", "Defeat")), False)
        self.assertEqual((sc.match.mode, sc.match.result), ("Terran vs Zerg", "win"))

    def test_war_thunder(self):
        wt, battle = local.WarThunder(), {"objectives": [{"primary": True}], "status": "running"}
        self.assertIsNone(self.answers(wt))
        self.assertIs(self.answers(wt, map_info={"valid": False}), False)
        self.assertIs(self.answers(wt, map_info={"valid": True}, mission={"objectives": None}), False)  # test drive
        self.assertIs(self.answers(wt, map_info={"valid": True}, mission=battle), True)
        self.assertIs(self.answers(wt, map_info={"valid": False}), True)
        wt.seen -= wt.GRACE + 1
        self.assertIs(self.answers(wt, map_info={"valid": False}), False)


class Wiring(unittest.TestCase):
    def test_every_tracker_belongs_to_a_game(self):
        engine = Engine(mock.Mock(config=DEFAULTS))
        self.assertEqual(set(OTHERS) - set(engine.trackers), {"apex", "overwatch", "rivals"})  # nothing tells about their matches
        self.assertLessEqual(set(engine.trackers), set(OTHERS))

    def test_pubg_starts_at_once(self):
        engine = Engine(mock.Mock(config=DEFAULTS))
        engine._match = mock.Mock()
        engine._other(DEFAULTS, "pubg", 1)
        self.assertIsInstance(engine._match.call_args[0][1], session.Late)
