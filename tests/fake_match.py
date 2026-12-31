"""Plays a 90 s fake match against the real recorder and a fake YouTube.

python tests/fake_match.py [--keep]   (--keep leaves the dashboard open on port 5179)
Opens a small window that flashes and beeps once per second.
"""
import ctypes
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import wave
import winsound
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

DATA = Path(tempfile.mkdtemp(prefix="riftclip-test-"))
os.environ.update(RIFTCLIP_DATA=str(DATA), RIFTCLIP_API="http://127.0.0.1:2998", RIFTCLIP_CLASS="RiftTest", RIFTCLIP_PORT="5179")
sys.path.insert(0, str(Path(__file__).parent.parent))
import numpy as np  # noqa: E402
import requests  # noqa: E402
import win32api  # noqa: E402
import win32con  # noqa: E402
import win32gui  # noqa: E402
from riftclip import app as riftclip, capture, youtube  # noqa: E402

start, playing = time.time(), True
EVENTS = [("ChampionKill", 16, {"VictimName": "Foe"}), ("ChampionKill", 20, {"VictimName": "Foe"}), ("Multikill", 20, {"KillStreak": 2}),
          ("ChampionKill", 60, {"KillerName": "Foe", "VictimName": "Me"}), ("DragonKill", 70, {"DragonType": "Fire", "Stolen": "False"}),
          ("GameEnd", 84, {"Result": "Win"})]
COVER = (45, 50)  # seconds during which the game counts as hidden
uploads, log = {}, []


class Fake(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *_):
        pass

    def reply(self, body, status=200, **headers):
        raw = json.dumps(body).encode()
        self.send_response(status)
        for k, v in headers.items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        if "allgamedata" in self.path:
            t = time.time() - start
            if not playing:
                return self.reply({}, 404)
            ev = [{"EventID": i, "EventName": n, "EventTime": at, "KillerName": "Me", **x} for i, (n, at, x) in enumerate(EVENTS) if at <= t]
            return self.reply({"activePlayer": {"riotId": "Me#EUW", "riotIdGameName": "Me"}, "gameData": {"gameTime": t, "gameMode": "ARAM"},
                               "allPlayers": [{"riotId": "Me#EUW", "championName": "Jinx", "rawChampionName": "game_character_displayname_Jinx",
                                               "team": "ORDER", "scores": {"kills": 7, "deaths": 2, "assists": 9}},
                                              {"riotId": "Foe#EUW", "championName": "Ahri", "team": "CHAOS"}], "events": {"Events": ev}})
        self.reply({"items": [{"id": v, "status": {"uploadStatus": "processed", "privacyStatus": "unlisted"}, "snippet": {"title": "t"}} for v in uploads]})

    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        self.reply({}, Location="http://127.0.0.1:2998/session")

    def do_PUT(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        a, b, size = map(int, re.match(r"bytes (\d+)-(\d+)/(\d+)", self.headers["Content-Range"]).groups())
        log.append((a, b, size, "game running" if playing else "after game"))
        if len(log) == 1:  # keep only half of the first chunk: the client must resume correctly
            return self.reply({}, 308, Range=f"bytes=0-{b // 2}")
        if b + 1 < size:
            return self.reply({}, 308, Range=f"bytes=0-{b}")
        uploads[f"vid{len(uploads)}"] = size
        self.reply({"id": f"vid{len(uploads) - 1}"})


def window():
    lit = [False]

    def proc(h, m, w, l):
        if m == win32con.WM_PAINT:
            dc, ps = win32gui.BeginPaint(h)
            win32gui.FillRect(dc, win32gui.GetClientRect(h), win32gui.GetStockObject(win32con.WHITE_BRUSH if lit[0] else win32con.BLACK_BRUSH))
            win32gui.EndPaint(h, ps)
            return 0
        return win32gui.DefWindowProc(h, m, w, l)

    wc = win32gui.WNDCLASS()
    wc.lpszClassName, wc.lpfnWndProc, wc.hInstance = "RiftTest", proc, win32api.GetModuleHandle(None)
    win32gui.RegisterClass(wc)
    h = win32gui.CreateWindowEx(win32con.WS_EX_TOPMOST | win32con.WS_EX_NOACTIVATE, "RiftTest", "riftclip test", win32con.WS_POPUP | win32con.WS_VISIBLE,
                                *map(int, os.environ.get("TEST_WINDOW", "200,200,640,360").split(",")), 0, 0, wc.hInstance, None)
    win32gui.ShowWindow(h, win32con.SW_SHOWNOACTIVATE)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as f:
        f.setnchannels(1), f.setsampwidth(2), f.setframerate(48000)
        f.writeframes((np.sin(np.arange(4800) * 2 * np.pi * 880 / 48000) * 1500).astype(np.int16).tobytes())
    beep, n = buf.getvalue(), 0
    while playing:
        win32gui.PumpWaitingMessages()
        t = time.time() - start
        on = t % 1 < .1
        if on and not lit[0]:
            threading.Thread(target=winsound.PlaySound, args=(beep, winsound.SND_MEMORY), daemon=True).start()
        if on != lit[0]:
            lit[0] = on
            win32gui.InvalidateRect(h, None, False)
            win32gui.UpdateWindow(h)
        time.sleep(.002)
    win32gui.DestroyWindow(h)


def measure(path):
    """Seconds between each flash and its beep."""
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-vf", "scale=1:1,format=gray", "-f", "rawvideo", "-"], capture_output=True).stdout
    light = np.frombuffer(raw, np.uint8) > 128
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-ac", "1", "-ar", "48000", "-f", "s16le", "-"], capture_output=True).stdout
    x = np.frombuffer(raw, np.int16).astype(float)
    # only the 880 Hz test tone, whatever else is playing on the PC
    k = np.exp(-2j * np.pi * 880 * np.arange(480) / 48000)
    tone = np.abs([(x[i:i + 480] * k).sum() / 480 for i in range(0, len(x) - 480, 96)])
    loud = tone > tone.max() * .4
    ons = lambda a, dt: np.flatnonzero(a[1:] & ~a[:-1]) * dt
    flashes, beeps = ons(light, 1 / 60), ons(loud, .002)
    return len(flashes), [round(float(beeps[np.argmin(abs(beeps - f))] - f), 3) for f in flashes] if len(beeps) else []


if __name__ == "__main__":
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
    youtube.API, youtube.UPLOAD, youtube.CHUNK = "http://127.0.0.1:2998", "http://127.0.0.1:2998/upload", 262144
    fake = ThreadingHTTPServer(("127.0.0.1", 2998), Fake)
    threading.Thread(target=fake.serve_forever, daemon=True).start()
    threading.Thread(target=window, daemon=True).start()
    covered = capture.is_covered
    seen = []

    def traced(hwnd):
        c = covered(hwnd) or COVER[0] <= time.time() - start < COVER[1]
        if not seen or seen[-1][1] != c:
            seen.append((round(time.time() - start, 1), c))
        return c
    capture.is_covered = traced
    a = riftclip.App()
    a.server = riftclip.Server(("127.0.0.1", 5179), riftclip.Handler)
    a.server.app = a
    threading.Thread(target=a.server.serve_forever, daemon=True).start()
    a.engine.start()
    time.sleep(38)
    a.engine.hotkey_at = time.time()  # what the hotkey thread sets
    time.sleep(6)
    first = a.store.clips()
    for c in first:
        print(c["label"], f"{c['duration']:.1f}s", c["size"], c["state"], "A/V offset:", measure(DATA / "pending" / c["file"]))
        print(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_name,width,height,avg_frame_rate,color_space,color_range,duration", "-of", "compact", DATA / "pending" / c["file"]], capture_output=True, text=True).stdout)
    a.youtube.token = {"access": "x", "refresh": "x", "expires": time.time() + 9999, "channel": {"id": "c", "title": "Test channel"}}
    a.youtube.start()
    time.sleep(42)
    print("uploads during game (must be 0):", len(log))
    a.youtube.paused_until = time.time() + 25
    playing = False
    time.sleep(20)
    m = a.store.clips()
    m = next((c for c in m if c["kind"] == "match"), None)
    if m:
        print("MATCH", f"{m['duration']:.1f}s", m["title"], m["events"])
        n, off = measure(DATA / "pending" / m["file"])
        print("flashes", n, "A/V offset min/max", min(off), max(off))
        check = subprocess.run(["ffmpeg", "-v", "warning", "-i", DATA / "pending" / m["file"], "-f", "null", "-"], capture_output=True, text=True)
        print("decoder warnings:", check.stderr[:400] or "none")
        print(a.youtube.describe(m)["description"])
    time.sleep(55)
    for c in a.store.clips():
        print(c["label"], c["state"], c["youtube_id"], c["error"], "size ok:", uploads.get(c["youtube_id"]) == c["size"])
    print("covered:", seen)
    print("first chunks", log[:3], "| left in pending:", [f.name for f in (DATA / "pending").iterdir()], "| buffer:", len(list((DATA / "buffer").iterdir())))
    print("errors:", repr(a.engine.error), repr(a.youtube.error))
    for headers in ({}, {"X-Riftclip": "1", "Origin": "https://evil.example"}, {"X-Riftclip": "1", "Host": "evil.example"}):
        print("foreign post ->", requests.post("http://127.0.0.1:5179/api/quit", headers=headers).status_code)
    if "--keep" in sys.argv:
        time.sleep(1200)
    a.engine.stop(), a.youtube.stop()
