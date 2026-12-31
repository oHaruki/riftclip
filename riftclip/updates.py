"""Asks GitHub now and then whether there is a newer release. Nothing is downloaded or installed."""
import os
import re
import threading

import requests

from . import __version__

LATEST = os.environ.get("RIFTCLIP_RELEASES", "https://api.github.com/repos/oHaruki/riftclip/releases/latest")
PAGE = "https://github.com/oHaruki/riftclip/releases/latest"
EVERY = 6 * 3600


def numbers(tag):
    """'v1.10.2' -> (1, 10, 2); None for anything that is not a plain version."""
    m = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", str(tag))
    return tuple(map(int, m.groups())) if m else None


class Updates:
    def __init__(self, store):
        self.store = store
        self.latest = ""
        self.closing = threading.Event()
        self.thread = threading.Thread(target=self._run, daemon=True)

    def newer(self):
        """The version to offer, empty when there is none or the check is switched off."""
        found = numbers(self.latest)
        return ".".join(map(str, found)) if self.store.config["check_updates"] and found and found > numbers(__version__) else ""

    def check(self):
        try:
            r = requests.get(LATEST, timeout=15, headers={"User-Agent": "riftclip", "Accept": "application/vnd.github+json"})
            if r.ok:
                self.latest = str(r.json().get("tag_name", ""))
        except (requests.RequestException, ValueError, AttributeError):
            pass  # offline: the next try is soon enough

    def start(self):
        self.thread.start()

    def stop(self):
        self.closing.set()

    def _run(self):
        wait = 10
        while not self.closing.wait(wait):
            wait = EVERY
            if self.store.config["check_updates"]:
                self.check()
            else:
                wait = 60  # switched on later: do not take hours to notice
