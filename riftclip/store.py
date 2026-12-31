"""Settings and the clip list. Everything lives in %LOCALAPPDATA%\\riftclip, never in the repo."""
import json
import os
import shutil
import sqlite3
import threading
import time
from pathlib import Path

from .games import OTHERS

DATA = Path(os.environ.get("RIFTCLIP_DATA") or Path(os.environ["LOCALAPPDATA"]) / "riftclip")
SEGMENTS = DATA / "buffer"   # rolling recording, wiped constantly
PENDING = DATA / "pending"   # finished clips waiting for YouTube
THUMBS = DATA / "thumbs"

DEFAULTS = {
    "league": True,
    "tarkov": True,
    **dict.fromkeys(OTHERS, True),
    "record_match": True,
    "triggers": {"kill": False, "double": True, "triple": True, "quadra": True,
                 "penta": True, "steal": True, "ace": True},
    "seconds_before": 12,
    "seconds_after": 5,
    "hotkey": "F8",
    "hotkey_seconds": 30,
    "bitrate_mbps": 12,
    "fps": 60,
    "mic": False,
    "auto_upload": True,
    "upload_during_game": False,
    "privacy": "unlisted",
    "max_pending_gb": 30,
    "check_updates": True,
}
LIMITS = {"seconds_before": (3, 40), "seconds_after": (1, 20), "hotkey_seconds": (10, 90),
          "bitrate_mbps": (4, 60), "max_pending_gb": (1, 200)}
CHOICES = {"hotkey": [f"F{i}" for i in range(6, 12)], "fps": [30, 60],
           "privacy": ["unlisted", "private", "public"]}

COLUMNS = {
    "id": "TEXT PRIMARY KEY", "created": "REAL", "game_id": "TEXT", "title": "TEXT",
    "label": "TEXT", "kind": "TEXT", "champion": "TEXT", "champion_key": "TEXT", "mode": "TEXT",
    "kda": "TEXT", "duration": "REAL", "size": "INTEGER", "file": "TEXT",
    # ready -> uploading -> processing -> online; error and missing are dead ends the user resolves
    "state": "TEXT", "approved": "INTEGER", "progress": "REAL", "error": "TEXT",
    "youtube_id": "TEXT", "channel_id": "TEXT", "privacy": "TEXT", "views": "INTEGER",
    "upload_url": "TEXT",
    # kind "match" is the whole game: events = JSON list of [second, type, text]
    "events": "TEXT", "result": "TEXT",
    "fav": "INTEGER",
    "game": "TEXT",  # a key of games.NAMES, empty in lists from before Tarkov
}


def clean_config(new, base):
    """Merge untrusted settings over base, dropping anything out of shape."""
    out = json.loads(json.dumps(base))
    for key, value in (new or {}).items():
        if key == "triggers" and isinstance(value, dict):
            for name in out["triggers"]:
                if isinstance(value.get(name), bool):
                    out["triggers"][name] = value[name]
        elif key in LIMITS and isinstance(value, (int, float)) and not isinstance(value, bool):
            low, high = LIMITS[key]
            out[key] = max(low, min(high, int(value)))
        elif key in CHOICES and value in CHOICES[key]:
            out[key] = value
        elif isinstance(DEFAULTS.get(key), bool) and isinstance(value, bool):
            out[key] = value
    return out


class Store:
    def __init__(self):
        for folder in (DATA, PENDING, THUMBS):
            folder.mkdir(parents=True, exist_ok=True)
        shutil.rmtree(SEGMENTS, ignore_errors=True)
        SEGMENTS.mkdir(exist_ok=True)
        self.lock = threading.RLock()
        self.config_path = DATA / "config.json"
        try:
            saved = json.loads(self.config_path.read_text("utf-8"))
        except (OSError, ValueError):
            saved = {}
        self.config = clean_config(saved, DEFAULTS)
        self.db = sqlite3.connect(DATA / "clips.db", check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        cols = ", ".join(f"{name} {kind}" for name, kind in COLUMNS.items())
        self.db.execute(f"CREATE TABLE IF NOT EXISTS clips ({cols})")
        have = {row[1] for row in self.db.execute("PRAGMA table_info(clips)")}
        for name, kind in COLUMNS.items():
            if name not in have:
                self.db.execute(f"ALTER TABLE clips ADD COLUMN {name} {kind}")
        self.db.execute("CREATE INDEX IF NOT EXISTS by_state ON clips (state)")
        self.db.commit()
        self.version = time.time_ns() // 1000  # moves with every change of the list, also across restarts

    def set_config(self, new):
        with self.lock:
            self.config = clean_config(new, self.config)
            tmp = self.config_path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.config, indent=2), "utf-8")
            tmp.replace(self.config_path)
            return self.config

    def add(self, **clip):
        with self.lock:
            names = list(clip)
            assert set(names) <= set(COLUMNS)
            self.db.execute(f"INSERT INTO clips ({','.join(names)}) VALUES ({','.join('?' * len(names))})",
                            [clip[n] for n in names])
            self.db.commit()
            self.version += 1

    def update(self, clip_id, **values):
        assert set(values) <= set(COLUMNS)
        with self.lock:
            sets = ", ".join(f"{n}=?" for n in values)
            self.db.execute(f"UPDATE clips SET {sets} WHERE id=?", [*values.values(), clip_id])
            self.db.commit()
            if set(values) != {"progress"}:  # reported on its own, see App.state
                self.version += 1

    def remove(self, clip_id):
        with self.lock:
            self.db.execute("DELETE FROM clips WHERE id=?", [clip_id])
            self.db.commit()
            self.version += 1

    def get(self, clip_id):
        with self.lock:
            row = self.db.execute("SELECT * FROM clips WHERE id=?", [clip_id]).fetchone()
        return dict(row) if row else None

    def clips(self, *states):
        where = f"WHERE state IN ({','.join('?' * len(states))})" if states else ""
        with self.lock:
            rows = self.db.execute(f"SELECT * FROM clips {where} ORDER BY created DESC", states).fetchall()
        return [dict(r) for r in rows]

    def pending_bytes(self):
        return sum(f.stat().st_size for f in PENDING.glob("*.mp4"))
