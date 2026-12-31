"""Start of the program and what the window can ask for."""
import ctypes
import json
import os
import re
import sys
import threading
import webbrowser
import winreg

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")  # numpy reserves 30 MB per thread otherwise

from . import __version__, desktop, updates  # noqa: E402
from .engine import Engine  # noqa: E402
from .games import NAMES  # noqa: E402
from .server import PORT, URL, Handler, Server, Server6  # noqa: E402
from .store import DATA, PENDING, THUMBS, Store  # noqa: E402
from .youtube import YouTube  # noqa: E402

# pages the guide may open, see web/js/guide.js
GUIDE = {"project": "https://console.cloud.google.com/projectcreate",
         "api": "https://console.cloud.google.com/apis/library/youtube.googleapis.com",
         "form": "https://console.cloud.google.com/auth/overview",
         "links": "https://console.cloud.google.com/auth/branding",
         "publish": "https://console.cloud.google.com/auth/audience",
         "file": "https://console.cloud.google.com/auth/clients/create",
         "verify": "https://www.youtube.com/verify"}
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def autostart(value=None):
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
        if value is True:
            command = " ".join(f'"{a}"' for a in desktop.own_command())
            winreg.SetValueEx(key, "riftclip", 0, winreg.REG_SZ, f"{command} --background")
        elif value is False:
            try:
                winreg.DeleteValue(key, "riftclip")
            except FileNotFoundError:
                pass
        try:
            return bool(winreg.QueryValueEx(key, "riftclip")[0])
        except FileNotFoundError:
            return False


class App:
    def __init__(self):
        self.store = Store()
        self.engine = Engine(self.store)
        self.youtube = YouTube(self.store, self.engine, PORT)
        self.updates = updates.Updates(self.store, self.engine, self.quit)
        self.server = None

    def quit(self):
        threading.Thread(target=self.server.shutdown, daemon=True).start()

    def state(self, since=""):
        """The clip list is only sent when it changed after version `since`; the window asks every 1.5 s."""
        version = self.store.version  # before reading the list, so a change in between is sent again
        yt, hidden = self.youtube, ("upload_url", "file", "channel_id")
        token = yt.token
        state = {
            "version": str(version),
            "games": NAMES,
            "progress": {c["id"]: c["progress"] for c in self.store.clips("uploading")},
            "game": {"active": self.engine.in_game, "error": self.engine.error, "busy": self.engine.busy,
                     "started": self.engine.started, **self.engine.info},
            "youtube": {"channel": (token or {}).get("channel"), "client": bool(yt.client()), "error": yt.error,
                        "secret_path": str(yt.secret_path)},
            "pending_bytes": self.store.pending_bytes(),
            "app": {"version": __version__, "update": self.updates.newer(), "updating": self.updates.status,
                    "error": self.updates.error},
            "config": {**self.store.config, "autostart": autostart()},
        }
        if since != state["version"]:
            state["clips"] = [{**{k: v for k, v in c.items() if k not in hidden}, "events": json.loads(c["events"] or "[]")}
                              for c in self.store.clips()]
        return state

    def action(self, path, body):
        yt, store = self.youtube, self.store
        if path == "/api/config":
            if isinstance(body.get("autostart"), bool):
                autostart(body["autostart"])
            store.set_config(body)
        elif path == "/api/connect":
            webbrowser.open(yt.login_url())  # Google blocks logins inside app windows
        elif path == "/api/guide":
            if body.get("page") not in GUIDE:
                raise ValueError("Unknown page")
            webbrowser.open(GUIDE[body["page"]])
        elif path == "/api/client":
            yt.save_client(body.get("text"))
        elif path == "/api/disconnect":
            yt.logout()
        elif path == "/api/update":
            if not self.updates.install():
                webbrowser.open(updates.PAGE)
                return {"page": True}
        elif path == "/api/dismiss":
            self.engine.error = yt.error = self.updates.error = ""
        elif path == "/api/quit":
            self.quit()
        elif m := re.fullmatch(r"/api/clip/([0-9a-f]{12})/(edit|delete|upload|open|fav)", path):
            clip = store.get(m[1])
            if not clip:
                raise KeyError(m[1])
            if m[2] == "edit":
                title, privacy = body.get("title"), body.get("privacy")
                if title is not None and not (isinstance(title, str) and 0 < len(title.strip()) <= 100):
                    raise ValueError("The title needs 1 to 100 characters")
                if privacy not in (None, "unlisted", "private", "public"):
                    raise ValueError("Unknown visibility")
                yt.edit(clip, title and title.strip(), privacy)
            elif m[2] == "fav":
                store.update(clip["id"], fav=int(body.get("on") is True))
            elif m[2] == "open":
                if clip["youtube_id"]:
                    webbrowser.open(f"https://www.youtube.com/watch?v={clip['youtube_id']}")
            elif m[2] == "upload":
                if clip["state"] in ("ready", "error"):
                    store.update(clip["id"], state="ready", approved=1, error=None)
                    yt.wake.set()
            else:
                if clip["state"] != "missing":
                    yt.delete(clip)
                store.remove(clip["id"])
                for f in (PENDING / f"{clip['id']}.mp4", THUMBS / f"{clip['id']}.jpg", THUMBS / f"{clip['id']}.mp4"):
                    try:
                        f.unlink(missing_ok=True)
                    except OSError:
                        pass  # still being uploaded; swept on the next start
        else:
            raise ValueError("Unknown action")

    def sweep(self):
        """Files whose clip is gone."""
        known = {c["id"] for c in self.store.clips()}
        for f in [*PENDING.iterdir(), *THUMBS.iterdir()]:
            if f.name.split(".")[0] not in known:
                f.unlink(missing_ok=True)


def main():
    ctypes.windll.shcore.SetProcessDpiAwareness(2)  # real pixels for window positions
    if sys.argv[1:2] == ["--install"]:
        return updates.finish(*sys.argv[2:4])
    if "--window" in sys.argv:
        return desktop.run_window(URL)
    background = "--background" in sys.argv
    try:
        server = Server(("127.0.0.1", PORT), Handler)
    except OSError:
        if not background:
            desktop.show_window()  # already running
        return
    if sys.stdout is None:  # pythonw has no console
        DATA.mkdir(parents=True, exist_ok=True)
        sys.stdout = sys.stderr = open(DATA / "riftclip.log", "w", encoding="utf-8", buffering=1)
    app = App()
    app.server, server.app = server, app
    try:  # Windows tries ::1 first for "localhost" and loses up to 2 s when nobody answers there
        second = Server6(("::1", PORT), Handler)
        second.app = app
        threading.Thread(target=second.serve_forever, daemon=True).start()
    except OSError:
        pass
    app.sweep()
    app.engine.start()
    app.youtube.start()
    app.updates.start()
    if not background:
        desktop.show_window()
    tray = desktop.Tray(lambda: threading.Thread(target=server.shutdown, daemon=True).start(), app.engine)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        desktop.close_window()
        app.engine.stop()
        app.youtube.stop()
        app.updates.stop()
        tray.stop()
