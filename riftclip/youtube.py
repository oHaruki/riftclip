"""Login, resumable uploads and channel management through the YouTube Data API."""
import base64
import hashlib
import json
import secrets
import threading
import time
import traceback
from datetime import datetime
from urllib.parse import urlencode

import requests
import win32crypt

from .games import NAMES
from .store import DATA, PENDING

SCOPE = "https://www.googleapis.com/auth/youtube"
API = "https://www.googleapis.com/youtube/v3"
UPLOAD = "https://www.googleapis.com/upload/youtube/v3/videos"
CHUNK = 16 * 1024 * 1024


class NeedLogin(Exception):
    pass


class ApiError(Exception):
    def __init__(self, response):
        self.status = response.status_code
        try:
            err = response.json()["error"]
            self.reason = (err.get("errors") or [{}])[0].get("reason", "")
            text = err.get("message", "")
        except (ValueError, KeyError, TypeError, AttributeError):
            self.reason, text = "", response.text[:200]
        super().__init__(f"YouTube {self.status}: {text}")


class YouTube:
    def __init__(self, store, engine, port):
        self.store, self.engine = store, engine
        self.redirect = f"http://localhost:{port}"
        self.secret_path, self.token_path = DATA / "client_secret.json", DATA / "token.bin"
        self.token, self.login, self.error = self._load(), None, ""
        self.paused_until = 0
        self.lock = threading.RLock()
        self.closing, self.wake = threading.Event(), threading.Event()
        self.thread = threading.Thread(target=self._run, daemon=True)

    # -- login

    def client(self):
        # Google's download has a longer name, client_secret_<id>.json
        for path in (self.secret_path, *sorted(DATA.glob("client_secret*.json"))):
            try:
                data = json.loads(path.read_text("utf-8"))
                if client := data.get("installed") or data.get("web"):
                    return client
            except (OSError, ValueError):
                pass
        return None

    def save_client(self, text):
        """The file from Google, picked in the guide."""
        try:
            data = json.loads(text)
            client = data.get("installed")
            good = client and all(isinstance(client.get(k), str) and client[k] for k in ("client_id", "client_secret"))
        except (TypeError, ValueError, AttributeError):
            data, good = {}, False
        if not good:
            raise ValueError("This file is not for a Desktop app. Do step 6 again and pick Desktop app" if "web" in data
                             else "That is the wrong file. Its name starts with client_secret")
        if self.token:
            raise ValueError("Disconnect YouTube in the settings first")
        if self.secret_path.exists():
            self.secret_path.replace(self.secret_path.with_suffix(".json.bak"))
        self.secret_path.write_text(json.dumps(data), "utf-8")

    def _load(self):
        """The token is encrypted for this Windows user."""
        try:
            return json.loads(win32crypt.CryptUnprotectData(self.token_path.read_bytes(), None, None, None, 0)[1])
        except Exception:
            return None

    def _keep(self, token):
        self.token = token
        if token:
            self.token_path.write_bytes(win32crypt.CryptProtectData(json.dumps(token).encode(), "riftclip", None, None, None, 0))
        else:
            self.token_path.unlink(missing_ok=True)

    def login_url(self):
        client = self.client()
        if not client:
            raise RuntimeError(f"Missing: {self.secret_path}")
        verifier, state = secrets.token_urlsafe(64), secrets.token_urlsafe(24)
        self.login = (state, verifier)
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        return "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode({
            "client_id": client["client_id"], "redirect_uri": self.redirect, "response_type": "code",
            "scope": SCOPE, "access_type": "offline", "prompt": "consent select_account", "state": state,
            "code_challenge": challenge, "code_challenge_method": "S256"})

    def finish_login(self, code, state):
        login, self.login = self.login, None
        if not login or not secrets.compare_digest(login[0], state):
            raise RuntimeError("Login expired, please connect again")
        client = self.client()
        r = requests.post("https://oauth2.googleapis.com/token", timeout=30, data={
            "client_id": client["client_id"], "client_secret": client["client_secret"], "code": code,
            "code_verifier": login[1], "grant_type": "authorization_code", "redirect_uri": self.redirect})
        if not r.ok:
            raise RuntimeError(f"Google refused the login: {r.text[:200]}")
        t = r.json()
        if SCOPE not in t.get("scope", "").split():
            raise RuntimeError("YouTube access was not ticked during the login")
        with self.lock:
            self.token = {"access": t["access_token"], "expires": time.time() + t["expires_in"],
                          "refresh": t["refresh_token"]}
            items = self.call("GET", "channels", params={"part": "snippet,status", "mine": "true"}).get("items")
            if not items:
                self.token = None
                raise RuntimeError("This Google account has no YouTube channel")
            self.token["channel"] = {"id": items[0]["id"], "title": items[0]["snippet"]["title"]}
            self._keep(self.token)
        self.error, self.paused_until = "", 0
        self.wake.set()

    def logout(self):
        with self.lock:
            token = self.token
            self._keep(None)
        if token:
            try:
                requests.post("https://oauth2.googleapis.com/revoke", data={"token": token["refresh"]}, timeout=10)
            except requests.RequestException:
                pass

    def _access(self):
        with self.lock:
            if not self.token:
                raise NeedLogin
            if time.time() > self.token["expires"] - 120:
                client = self.client()
                if not client:
                    raise NeedLogin
                r = requests.post("https://oauth2.googleapis.com/token", timeout=30, data={
                    "client_id": client["client_id"], "client_secret": client["client_secret"],
                    "refresh_token": self.token["refresh"], "grant_type": "refresh_token"})
                if r.status_code in (400, 401):
                    self._keep(None)
                    self.error = "Your YouTube login expired, please connect again"
                    raise NeedLogin
                r.raise_for_status()
                t = r.json()
                self._keep({**self.token, "access": t["access_token"], "expires": time.time() + t["expires_in"]})
            return self.token["access"]

    def call(self, method, path, **kw):
        r = requests.request(method, f"{API}/{path}", timeout=30,
                             headers={"Authorization": f"Bearer {self._access()}"}, **kw)
        if not r.ok:
            raise ApiError(r)
        return r.json() if r.content else {}

    # -- one video

    def describe(self, clip):
        when = datetime.fromtimestamp(clip["created"]).strftime("%d %b %Y, %H:%M")
        game = NAMES.get(clip.get("game") or "lol", "")
        facts = [clip["champion"], clip["mode"], clip["kda"] and f"KDA {clip['kda']}", when]
        return {"title": clip["title"].replace("<", "").replace(">", "")[:100] or "Clip",
                "description": "\n".join(f for f in [game, *facts] if f) + self.chapters(clip),
                "tags": [t for t in (game, clip["champion"], clip["mode"] if (clip.get("game") or "lol") != "lol" else "", clip["label"]) if t],
                "categoryId": "20"}

    @staticmethod
    def chapters(clip):
        """YouTube turns these lines into chapters: first at 0:00, each at least 10 s long."""
        lines, last = ["0:00 Start"], 0
        for at, _, text in json.loads(clip.get("events") or "[]"):
            at = max(0, int(at) - 8)  # land shortly before the action
            if at - last >= 10 and clip["duration"] - at >= 10:
                lines.append(f"{at // 3600}:{at // 60 % 60:02d}:{at % 60:02d} {text}" if at >= 3600 else f"{at // 60}:{at % 60:02d} {text}")
                last = at
        return "\n\n" + "\n".join(lines) if len(lines) >= 3 else ""

    def _long_allowed(self):
        items = self.call("GET", "channels", params={"part": "status", "mine": "true"}).get("items") or [{}]
        return items[0].get("status", {}).get("longUploadsStatus") not in ("eligible", "disallowed")

    def edit(self, clip, title=None, privacy=None):
        clip = {**clip, "title": title or clip["title"], "privacy": privacy or clip["privacy"]}
        if clip["youtube_id"]:
            self.call("PUT", "videos", params={"part": "snippet,status"}, json={
                "id": clip["youtube_id"], "snippet": self.describe(clip),
                "status": {"privacyStatus": clip["privacy"], "selfDeclaredMadeForKids": False}})
        self.store.update(clip["id"], title=clip["title"], privacy=clip["privacy"])

    def delete(self, clip):
        if clip["youtube_id"]:
            try:
                self.call("DELETE", "videos", params={"id": clip["youtube_id"]})
            except ApiError as e:
                if e.status != 404:
                    raise

    def _upload(self, clip):
        path = PENDING / clip["file"]
        size = path.stat().st_size
        url, sent = clip["upload_url"], 0
        if url:  # interrupted earlier: ask how much arrived
            r = requests.put(url, headers={"Content-Range": f"bytes */{size}"}, timeout=60)
            if r.status_code in (200, 201):
                return r.json()["id"]
            if r.status_code == 308:
                sent = self._received(r)
            elif r.status_code >= 500:
                raise ApiError(r)
            else:
                url = None
        if not url:
            r = requests.post(UPLOAD, params={"uploadType": "resumable", "part": "snippet,status"}, timeout=60,
                              headers={"Authorization": f"Bearer {self._access()}", "X-Upload-Content-Type": "video/mp4",
                                       "X-Upload-Content-Length": str(size)},
                              json={"snippet": self.describe(clip),
                                    "status": {"privacyStatus": clip["privacy"], "selfDeclaredMadeForKids": False}})
            if not r.ok:
                raise ApiError(r)
            url = r.headers["Location"]
        self.store.update(clip["id"], state="uploading", upload_url=url, progress=sent / size, error=None,
                          channel_id=self.token["channel"]["id"])
        with open(path, "rb") as f:
            while True:
                if self.closing.is_set() or not self._may_upload(clip["id"]):
                    return None  # resumes later from the same place
                f.seek(sent)
                chunk = f.read(CHUNK)
                r = requests.put(url, data=chunk, timeout=300, headers={
                    "Content-Range": f"bytes {sent}-{sent + len(chunk) - 1}/{size}"})
                if r.status_code in (200, 201):
                    return r.json()["id"]
                if r.status_code != 308:
                    raise ApiError(r)
                sent = self._received(r)
                self.store.update(clip["id"], progress=sent / size)

    @staticmethod
    def _received(response):
        done = response.headers.get("Range")
        return int(done.rsplit("-", 1)[1]) + 1 if done else 0

    # -- worker

    def _may_upload(self, clip_id=None):
        if clip_id and not self.store.get(clip_id):
            return False
        return not self.engine.in_game or self.store.config["upload_during_game"]

    def start(self):
        self.thread.start()

    def stop(self):
        self.closing.set()
        self.wake.set()
        self.thread.join(15)

    def _run(self):
        checked = synced = 0
        while not self.closing.is_set():
            self.wake.wait(5)
            self.wake.clear()
            if self.closing.is_set() or not self.token:
                continue
            try:
                if time.time() - checked > 20:
                    checked = time.time()
                    self._check_processing()
                if time.time() - synced > 1800:
                    synced = time.time()
                    self._sync()
                if time.time() > self.paused_until and self._may_upload():
                    self._upload_next()
            except NeedLogin:
                pass
            except requests.RequestException:
                self.error = "No connection to YouTube, trying again soon"
                self.closing.wait(20)
            except ApiError as e:
                self._limit(e)
            except Exception as e:
                traceback.print_exc()
                self.error = str(e)
                self.closing.wait(20)

    def _limit(self, e):
        self.error = str(e)
        if e.reason in ("quotaExceeded", "uploadLimitExceeded", "rateLimitExceeded"):
            self.error = "YouTube daily limit reached, the clips wait here and upload later"
            self.paused_until = time.time() + 3600
        else:
            self.paused_until = time.time() + 120

    def _upload_next(self):
        queue = [c for c in self.store.clips("uploading", "ready") if c["approved"]]
        if not queue:
            return
        clip = min(queue, key=lambda c: (c["kind"] == "match", c["created"]))  # short ones first
        if not (PENDING / clip["file"]).exists():
            self.store.update(clip["id"], state="error", error="The local file is missing")
            return
        if clip["duration"] > 895 and not clip["upload_url"] and not self._long_allowed():
            self.store.update(clip["id"], state="error", approved=0, error="Your channel can only upload videos up to 15 minutes. "
                              "Verify it once at youtube.com/verify, then upload again here.")
            return
        try:
            video = self._upload(clip)
        except ApiError as e:
            if e.status == 400:
                self.store.update(clip["id"], state="error", error=str(e), upload_url=None)
                return
            if e.status in (404, 410):
                self.store.update(clip["id"], upload_url=None)
            raise
        if not video:
            return
        self.error = ""
        if self.store.get(clip["id"]):
            self.store.update(clip["id"], state="processing", youtube_id=video, upload_url=None, progress=1)
            now = self.store.get(clip["id"])  # renamed while it was uploading
            if (now["title"], now["privacy"]) != (clip["title"], clip["privacy"]):
                self.edit(now)
        else:  # deleted in the dashboard while the last chunk was on its way
            self.call("DELETE", "videos", params={"id": video})
        self.wake.set()

    def _videos(self, ids, part):
        found = {}
        for i in range(0, len(ids), 50):
            for v in self.call("GET", "videos", params={"part": part, "id": ",".join(ids[i:i + 50])}).get("items", []):
                found[v["id"]] = v
        return found

    def _check_processing(self):
        """The local file only goes once YouTube confirms it can play the video."""
        clips = self.store.clips("processing")
        found = self._videos([c["youtube_id"] for c in clips], "status") if clips else {}
        for clip in clips:
            status = found.get(clip["youtube_id"], {}).get("status", {})
            state = status.get("uploadStatus")
            if state == "processed":
                (PENDING / clip["file"]).unlink(missing_ok=True)
                self.store.update(clip["id"], state="online", file=None, privacy=status.get("privacyStatus", clip["privacy"]))
            elif state in ("failed", "rejected", "deleted"):
                why = status.get("failureReason") or status.get("rejectionReason") or state
                self.store.update(clip["id"], state="error", approved=0, youtube_id=None,
                                  error=f"YouTube rejected the video ({why}). The clip is still on this PC.")

    def _sync(self):
        """Pick up views and changes made in YouTube Studio."""
        mine = self.token["channel"]["id"]
        clips = [c for c in self.store.clips("online", "missing") if c["channel_id"] == mine]
        found = self._videos([c["youtube_id"] for c in clips], "snippet,status,statistics") if clips else {}
        for clip in clips:
            v = found.get(clip["youtube_id"])
            if v:
                self.store.update(clip["id"], state="online", title=v["snippet"]["title"],
                                  privacy=v["status"]["privacyStatus"],
                                  views=int(v.get("statistics", {}).get("viewCount", 0)))
            else:
                self.store.update(clip["id"], state="missing")
