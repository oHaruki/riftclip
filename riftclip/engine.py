"""Waits for a match, a raid or another game, records it, cuts highlights."""
import ctypes
import json
import os
import shutil
import threading
import time
import traceback
import uuid
import winsound

import requests
import urllib3
import win32con
import win32gui

from . import capture
from .games import cs2, dota, fortnite, league, local, logs, replays, riot, rocketleague, session, tarkov, valorant
from .store import DATA, PENDING, SEGMENTS, THUMBS

urllib3.disable_warnings()  # Riot's local endpoint uses a self-signed certificate
API = os.environ.get("RIFTCLIP_API", "https://127.0.0.1:2999")
PATIENCE = 90  # seconds a game gets to tell about its matches before everything is recorded


class Engine:
    def __init__(self, store):
        self.store = store
        self.in_game = False
        self.info = {}
        self.error = ""
        self.busy = ""
        self.started = 0
        self.closing = threading.Event()
        self.hotkey_at = None
        self.last_clip = None
        self.raids = tarkov.Log()
        self.trackers = {"cs2": cs2.CS2(), "valorant": valorant.Valorant(), "fortnite": fortnite.Fortnite(), "dota2": dota.Dota(),
                         "deadlock": logs.Deadlock(), "rocketleague": rocketleague.RocketLeague(), "siege": replays.Siege(),
                         "pubg": replays.Pubg(), "wow": logs.Warcraft(), "hearthstone": logs.Hearthstone(),
                         "starcraft2": local.StarCraft(), "warthunder": local.WarThunder(), "tanks": replays.Tanks(),
                         "warships": replays.Warships(), "roblox": logs.Roblox()}
        self.opened = (None, 0)  # window of the running game, since when
        self.reporting = {}      # which games were asked to report
        self.closed = set()      # games whose tracker knows that they are closed
        self.asked = set()       # matches whose result the League client does not know
        self.http = requests.Session()
        self.http.trust_env = False
        self.threads = [threading.Thread(target=self._guard, args=(f,), daemon=True)
                        for f in (self._watch, self._hotkey, self._results)]

    def start(self):
        for t in self.threads:
            t.start()

    def stop(self):
        self.closing.set()
        for t in self.threads:
            t.join(600)  # quitting mid-match still saves what was recorded

    def _guard(self, loop):
        while not self.closing.is_set():
            try:
                loop()
            except Exception as e:
                traceback.print_exc()
                self.error = str(e)
                self.closing.wait(5)

    # -- match loop

    def _fetch(self):
        try:
            r = self.http.get(f"{API}/liveclientdata/allgamedata", verify=False, timeout=2)
            data = r.json() if r.ok else None
            return data if data and "gameData" in data else None
        except (requests.RequestException, ValueError):
            return None

    def _watch(self):
        while not self.closing.wait(2):
            cfg = self.store.config
            hwnd = league.find_game()
            if cfg["league"] and hwnd and self._fetch():
                high = league.Highlighter(cfg)
                self._match(hwnd, high, lambda: self._league(high))
            hwnd = tarkov.find_game()
            if not hwnd:
                self.raids.skip()
            elif self.raids.read() and cfg["tarkov"]:
                high = tarkov.Raid(cfg, self.raids)
                self._match(hwnd, high, high.poll)
            for game, tracker in self.trackers.items():
                if self.reporting.get(game) != cfg[game] and "RIFTCLIP_DATA" not in os.environ:  # not in tests
                    self.reporting[game] = cfg[game]
                    tracker.install(cfg[game], int(os.environ.get("RIFTCLIP_PORT", 5178)))
            other = session.find_game(cfg)
            for game in self.trackers.keys() - self.closed - {other and other[0]}:
                self.trackers[game].skip()
                self.closed.add(game)
            if other:
                self._other(cfg, *other)

    def _other(self, cfg, game, hwnd):
        if self.opened[0] != hwnd:
            self.opened = (hwnd, time.time())
        self.closed.discard(game)
        tracker = self.trackers.get(game)
        playing = tracker.read() if tracker else None
        if tracker and tracker.late:
            high = session.Late(cfg, game, hwnd, tracker)
        elif playing:
            high = session.Match(cfg, game, hwnd, tracker)
        elif playing is None and (not tracker or time.time() - self.opened[1] > PATIENCE):
            high = session.Session(cfg, game, hwnd, tracker)
        else:
            return
        self._match(hwnd, high, high.poll)

    # -- results of League matches: the game is often closed before it reports them, the client knows them afterwards

    def _ask_result(self):
        for _ in range(5):
            found = riot.league_result(riot.league_games(), self.started)
            if found is not None:
                return found
            if self.closing.wait(2):
                break
        return ""

    def _results(self):
        while not self.closing.wait(30):
            lock = riot.league_lock()
            if lock and not self.in_game:
                self._fill_results(lock)

    def _fill_results(self, lock):
        now = time.time()
        missing = [c for c in self.store.clips() if c["kind"] == "match" and (c["game"] or "lol") == "lol"
                   and not c["result"] and (c["id"], lock) not in self.asked]
        games = riot.league_games(lock) if missing else None
        if games is None:
            return
        for c in missing:
            found = riot.league_result(games, c["created"])
            if found:
                new = {"result": found}
                if c["state"] == "ready" and c["title"] == league.match_title(c, ""):  # not on YouTube yet
                    new["title"] = league.match_title(c, found)
                self.store.update(c["id"], **new)
            elif found == "" or now - c["created"] > 2 * 3600:
                self.asked.add((c["id"], lock))  # until the client is started again, maybe with another account

    def _league(self, high):
        data = self._fetch()
        return high.feed(data, time.time()) if data else None

    def _match(self, hwnd, high, poll):
        """poll() returns new highlights, or None when the match cannot be reached any more."""
        cfg = self.store.config
        game_id = uuid.uuid4().hex[:12]
        audio, video, videos = capture.Audio(cfg["mic"]), None, []
        hidden, waiting, retry_at = [], [], 0
        misses, next_fetch, full = 0, 0, None
        self.hotkey_at, self.in_game, self.error = None, True, ""
        self.started = time.time()
        if cfg["record_match"]:
            if shutil.disk_usage(DATA).free < 15e9:
                self.error = "Less than 15 GB free, only highlights are recorded this match"
            elif self.store.pending_bytes() > cfg["max_pending_gb"] * 1e9:
                self.error = "Temporary storage is full, only highlights are recorded this match"
            else:
                full = capture.MatchFile(SEGMENTS, audio)
        try:
            while not self.closing.is_set():
                now = time.time()
                if video is None or not video.alive():
                    if video is not None and video.error():
                        self.error = f"Recording restarted: {video.error()}"
                    if now >= retry_at and win32gui.IsWindow(hwnd) and not win32gui.IsIconic(hwnd):
                        retry_at = now + 5
                        try:
                            video = capture.Video(SEGMENTS, hwnd, cfg["fps"], cfg["bitrate_mbps"])
                            videos.append(video)
                        except RuntimeError as e:
                            self.error = str(e)
                for v in videos:
                    v.poll()
                for v in [v for v in videos[:-1] if now - v.end() > capture.BUFFER_SECONDS]:
                    v.wipe()
                    videos.remove(v)

                covered = capture.is_covered(hwnd)
                if covered and (not hidden or hidden[-1][1] is not None):
                    hidden.append((now - 0.4, None))
                elif not covered and hidden and hidden[-1][1] is None:
                    hidden[-1] = (hidden[-1][0], now + 0.2)
                hidden = [h for h in hidden if h[1] is None or now - h[1] < capture.BUFFER_SECONDS]

                if full:
                    for v in videos:
                        full.add(v, hidden, now - 2)

                if now >= next_fetch:
                    next_fetch = now + 1
                    high.config = self.store.config
                    news = poll()
                    if news is not None:
                        misses = 0
                        waiting += news
                        self.info = {**high.info, "game": high.game}
                    else:
                        misses += 1
                        if misses >= high.patience or not win32gui.IsWindow(hwnd):
                            break
                if self.hotkey_at:
                    at, self.hotkey_at = self.hotkey_at, None
                    high.pressed(at)
                    waiting.append({"kind": "manual", "label": "Clip", "anchor": at, "end": at + 1,
                                    "start": at - self.store.config["hotkey_seconds"]})
                clip = high.due(now)
                if clip:
                    waiting.append(clip)
                for clip in [c for c in waiting if now >= c["end"] + 1.5]:
                    waiting.remove(clip)
                    self._save(clip, videos, audio, hidden, high, game_id)
                self.closing.wait(0.25)
        finally:
            clip = high.due(0, force=True)
            if video:
                video.stop()
            for c in waiting + ([clip] if clip else []):
                self._save(c, videos, audio, hidden, high, game_id)
            if full:
                for v in videos:
                    full.add(v, hidden, time.time())
            audio.stop()
            for v in videos:
                v.wipe()
            self.in_game, self.info = False, {}
            if full:
                self._save_match(full, high, game_id)

    def _save_match(self, full, high, game_id):
        self.busy = "Saving the match"
        try:
            since = high.since()
            skip = full.trim(since, high.until())
            if full.seconds < 60:
                return
            clip_id, info = uuid.uuid4().hex[:12], high.info
            out = PENDING / f"{clip_id}.mp4"
            length = full.finish(out, THUMBS / f"{clip_id}.jpg", skip)
            if high.game == "lol" and not high.result:
                high.result = self._ask_result()
            events = [[round(full.position(at), 1), kind, text] for at, kind, text in high.timeline if at >= since]
            cfg = self.store.config
            self.store.add(id=clip_id, created=max(self.started, since), game_id=game_id, kind="match", label=high.label, game=high.game,
                           champion=info["champion"], champion_key=info["champion_key"], mode=info["mode"],
                           kda=info["kda"], duration=length, size=out.stat().st_size, title=high.title(length), file=out.name,
                           state="ready", approved=int(cfg["auto_upload"]), progress=0, privacy=cfg["privacy"],
                           views=0, events=json.dumps(events), result=high.result)
        except Exception as e:
            traceback.print_exc()
            self.error = f"The match could not be saved: {e}"
        finally:
            full.wipe()
            self.busy = ""

    def _save(self, clip, videos, audio, hidden, high, game_id):
        try:
            if self.store.pending_bytes() > self.store.config["max_pending_gb"] * 1e9:
                raise RuntimeError("Temporary storage is full, clip dropped. Connect YouTube or delete clips.")
            window = capture.visible_window(clip["start"], clip["end"], clip["anchor"], hidden)
            if not window:
                raise RuntimeError(f"{clip['label']} dropped: another window covered the game")
            video = next((v for v in reversed(videos) if v.covers(clip["anchor"] - 1)), None)
            if not video:
                raise RuntimeError(f"{clip['label']}: nothing was recorded")
            clip_id = uuid.uuid4().hex[:12]
            out = PENDING / f"{clip_id}.mp4"
            length = capture.make_clip(video, audio, *window, out, THUMBS / f"{clip_id}.jpg")
            cfg, info = self.store.config, high.info
            self.store.add(id=clip_id, created=clip["anchor"], game_id=game_id, kind=clip["kind"],
                           label=clip["label"], game=high.game, champion=info["champion"], champion_key=info["champion_key"],
                           mode=info["mode"], kda=info["kda"], duration=length, size=out.stat().st_size,
                           title=high.clip_title(clip),
                           file=out.name, state="ready", approved=int(cfg["auto_upload"]), progress=0,
                           privacy=cfg["privacy"], views=0)
            self.last_clip = time.time()
            if clip["kind"] == "manual":
                winsound.MessageBeep(winsound.MB_OK)
        except Exception as e:
            traceback.print_exc()
            self.error = str(e)

    # -- hotkey: RegisterHotKey, not a keyboard hook (anti-cheats dislike those)

    def _hotkey(self):
        user32, active = ctypes.windll.user32, None
        try:
            while not self.closing.wait(0.03):
                want = self.store.config["hotkey"] if self.in_game else None
                if want != active:
                    if active:
                        user32.UnregisterHotKey(None, 1)
                    active = want
                    if want and not user32.RegisterHotKey(None, 1, win32con.MOD_NOREPEAT, getattr(win32con, f"VK_{want}")):
                        self.error = f"{want} is already used by another program"
                while True:
                    code, msg = win32gui.PeekMessage(None, win32con.WM_HOTKEY, win32con.WM_HOTKEY, win32con.PM_REMOVE)
                    if not code:
                        break
                    self.hotkey_at = time.time()
        finally:
            if active:
                user32.UnregisterHotKey(None, 1)
