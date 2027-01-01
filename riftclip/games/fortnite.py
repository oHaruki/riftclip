"""Fortnite: the log file tells when the game joins a server and when it is back in the lobby."""
import os
import re
from datetime import datetime, timezone
from pathlib import Path

from .session import Live, Tracker

LOG = Path(os.environ.get("LOCALAPPDATA", "")) / "FortniteGame/Saved/Logs/FortniteGame.log"
LOAD = re.compile(rb"^\[([\d.:-]+)\]\[[ \d]+\]LogLoad: LoadMap: ([^?\s]+)")
SERVER = re.compile(rb"\d+\.\d+\.\d+\.\d+:")


class Fortnite(Tracker):
    def __init__(self):
        super().__init__()
        self.head, self.at, self.rest = b"", 0, b""
        self.old, self.closed, self.known = b"", False, False

    @staticmethod
    def top():
        """The first line has the time the game was started, so it is different for every log."""
        try:
            with open(LOG, "rb") as f:
                return f.readline(200)
        except OSError:
            return b""

    def skip(self):
        super().skip()
        if not self.closed:  # the next start writes a new log, this one is over
            self.old, self.closed, self.known = self.top(), True, False

    def read(self):
        self.closed = False
        head = self.top()
        if not head or head == self.old:
            return None
        if head != self.head:
            self.head, self.at, self.rest, self.known = head, 0, b"", False
        try:
            with open(LOG, "rb") as f:
                f.seek(self.at)
                new = f.read()
        except OSError:
            new = b""
        self.at += len(new)
        *lines, self.rest = (self.rest + new).split(b"\n")
        for line in lines:
            if found := LOAD.match(line):
                self.loaded(*found.groups())
        return self.running() if self.known else None

    def loaded(self, when, target):
        self.known = True
        if self.running():
            at = datetime.strptime(when.decode(), "%Y.%m.%d-%H.%M.%S:%f").replace(tzinfo=timezone.utc)
            self.end(at.timestamp())
        if SERVER.match(target):
            self.match = Live()
