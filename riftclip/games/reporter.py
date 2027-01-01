"""Valve's Game State Integration: a game reports its match to riftclip by itself.

It only does so when a small file in its cfg folder asks for it, and it reads that file when it starts.
"""
import hmac
import re
import secrets
import threading
import time

from .session import Tracker

SILENCE = 35  # seconds; the games report at least every 10
SCORE = (("kills", "kill", "Kill"), ("deaths", "death", "Death"), ("assists", "assist", "Assist"))


class Reporter(Tracker):
    FILE = CFG = ""

    def __init__(self):
        super().__init__()
        self.token, self.heard, self.lock = "", 0, threading.Lock()

    def folders(self):
        raise NotImplementedError

    def install(self, on, port):
        """Puts the file there, or takes it away when the game is switched off."""
        for folder in self.folders():
            file = folder / self.FILE
            try:
                if not on:
                    file.unlink(missing_ok=True)
                    continue
                have = file.read_text("utf-8") if file.exists() else ""
                known = re.search(r'"token"\s+"(\w+)"', have)
                self.token = self.token or (known[1] if known else secrets.token_hex(16))
                if have != (want := self.CFG % (port, self.token)):
                    folder.mkdir(exist_ok=True)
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
        raise NotImplementedError

    def count(self, stats, now):
        """New kills, deaths and assists go to the timeline."""
        if not all(isinstance(stats.get(k), int) for k, _, _ in SCORE):
            return
        new = [stats[k] for k, _, _ in SCORE]
        for before, after, (_, kind, text) in zip(self.match.stats or new, new, SCORE):
            self.match.timeline += [[now, kind, text] for _ in range(after - before)]
        self.match.stats, self.match.kda = new, "/".join(map(str, new))
