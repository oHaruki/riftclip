"""Asks Riot's own programs on this PC, the League client and the Riot Client. Never touches a game itself."""
import json
import os
from pathlib import Path

import requests
import urllib3

urllib3.disable_warnings()  # both use a self-signed certificate
CLIENT = Path(os.environ.get("LOCALAPPDATA", "")) / "Riot Games/Riot Client/Config/lockfile"
INSTALLS = Path(os.environ.get("PROGRAMDATA", "C:/ProgramData")) / "Riot Games/RiotClientInstalls.json"
HISTORY = "/lol-match-history/v1/products/lol/current-summoner/matches?begIndex=0&endIndex=19"
_http = requests.Session()
_http.trust_env = False


def read_lock(path):
    """What a running client wrote about itself, "" when it is closed."""
    try:
        return Path(path).read_text("utf-8")
    except OSError:
        return ""


def get(lock, path):
    """The answer of the client behind a lock, or None."""
    try:
        _, _, port, password, protocol = lock.strip().split(":")
        r = _http.get(f"{protocol}://127.0.0.1:{port}{path}", auth=("riot", password), verify=False, timeout=3)
        return r.json() if r.ok else None
    except (requests.RequestException, ValueError):
        return None


def league_lock():
    try:
        folders = list(json.loads(INSTALLS.read_text("utf-8"))["associated_client"])
    except (OSError, ValueError, KeyError, TypeError):
        folders = []
    return next(filter(None, (read_lock(Path(f) / "lockfile") for f in [*folders, "C:/Riot Games/League of Legends"])), "")


def league_games(lock=None):
    """The last matches of the account that is logged in, or None when the client cannot be asked."""
    data = get(lock or league_lock(), HISTORY)
    try:
        return data["games"]["games"]
    except (KeyError, TypeError):
        return None


def league_result(games, started):
    """win, loss, "" for a match that does not count, None when no match was running at that time."""
    for g in games or []:
        began = g.get("gameCreation", 0) / 1000
        if not began - 60 <= started <= began + g.get("gameDuration", 0):
            continue
        stats = (g.get("participants") or [{}])[0].get("stats") or {}
        remake = stats.get("gameEndedInEarlySurrender") or str(g.get("endOfGameResult")).startswith("Abort")
        return "" if remake or "win" not in stats else "win" if stats["win"] else "loss"
    return None
