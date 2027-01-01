"""The local web server behind the window. Only this PC can reach it."""
import html
import json
import os
import re
import socket
import socketserver
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import desktop
from .store import PENDING, THUMBS
from .youtube import ApiError, NeedLogin

PORT = int(os.environ.get("RIFTCLIP_PORT", 5178))
URL = f"http://localhost:{PORT}/"
WEB = Path(__file__).parent / "web"


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *_):
        pass

    def send(self, body, status=200, kind="application/json", **headers):
        if not isinstance(body, bytes):
            body = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        # YouTube's player refuses to start without a referrer
        self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
        for k, v in headers.items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def local(self):
        """Other websites must not reach this server (DNS rebinding, cross-site posts)."""
        hosts = {f"localhost:{PORT}", f"127.0.0.1:{PORT}"}
        origin = self.headers.get("Origin")
        return self.headers.get("Host") in hosts and (not origin or origin.removeprefix("http://") in hosts)

    def do_GET(self):
        if not self.local():
            return self.send({"error": "forbidden"}, 403)
        url = urlparse(self.path)
        app = self.server.app
        if url.path == "/":
            query = {k: v[0] for k, v in parse_qs(url.query).items()}
            if "state" in query:
                try:
                    if "code" not in query:
                        raise RuntimeError("Login cancelled")
                    app.youtube.finish_login(query["code"], query["state"])
                    text = "YouTube is connected."
                except Exception as e:
                    app.youtube.error = text = str(e)
                page = f"<!DOCTYPE html><meta charset=utf-8><title>riftclip</title><body style='font:18px system-ui;padding:15vh 10vw;background:#111214;color:#e6e6e6'><p>{html.escape(text)}<p>You can close this tab."
                return self.send(page.encode(), kind="text/html; charset=utf-8")
            return self.send((WEB / "index.html").read_bytes(), kind="text/html; charset=utf-8")
        if url.path == "/icon":
            return self.file(desktop.ICON, "image/x-icon")
        m = re.fullmatch(r"/web/((?:js/)?\w+\.(js|css))", url.path)
        if m:
            return self.file(WEB / m[1], {"js": "text/javascript", "css": "text/css"}[m[2]] + "; charset=utf-8")
        if url.path == "/api/state":
            return self.send(app.state(parse_qs(url.query).get("since", [""])[0]))
        m = re.fullmatch(r"/(local|thumb|preview)/([0-9a-f]{12})", url.path)
        if m:
            clip_id = m[2]
            path, kind = {"local": (PENDING / f"{clip_id}.mp4", "video/mp4"),
                          "preview": (THUMBS / f"{clip_id}.mp4", "video/mp4"),
                          "thumb": (THUMBS / f"{clip_id}.jpg", "image/jpeg")}[m[1]]
            return self.file(path, kind, keep=m[1] != "local")
        self.send({"error": "not found"}, 404)

    def file(self, path, kind, keep=False):
        try:
            f = open(path, "rb")
        except OSError:
            return self.send({"error": "not found"}, 404)
        with f:
            size = os.fstat(f.fileno()).st_size
            start, end, status = 0, size - 1, 200
            m = re.fullmatch(r"bytes=(\d+)-(\d*)", self.headers.get("Range", ""))
            if m:
                start, end, status = int(m[1]), min(int(m[2] or size - 1), size - 1), 206
                if start > end:
                    return self.send(b"", 416, kind, **{"Content-Range": f"bytes */{size}"})
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Accept-Ranges", "bytes")
            # pictures never change, the interface does with every update
            self.send_header("Cache-Control", "private, max-age=31536000, immutable" if keep else "no-cache")
            self.send_header("Content-Length", str(end - start + 1))
            if status == 206:
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.end_headers()
            f.seek(start)
            left = end - start + 1
            try:
                while left and (block := f.read(min(left, 1 << 18))):
                    self.wfile.write(block)
                    left -= len(block)
            except OSError:
                self.close_connection = True

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        if self.path in ("/gsi/cs2", "/gsi/dota2"):
            return self.reported(self.path[5:], length)
        if not self.local() or self.headers.get("X-Riftclip") != "1" or length > 65536:
            self.close_connection = True
            return self.send({"error": "forbidden"}, 403)
        try:
            body = json.loads(self.rfile.read(length) or b"{}")
            self.send(self.server.app.action(urlparse(self.path).path, body) or {"ok": True})
        except NeedLogin:
            self.send({"error": "Please connect YouTube first"}, 409)
        except KeyError:
            self.send({"error": "Clip not found"}, 404)
        except (ApiError, RuntimeError, ValueError, OSError) as e:
            self.send({"error": str(e)}, 400)


    def reported(self, game, length):
        """Counter-Strike and Dota report here; they cannot send our header but know a token, see games/reporter.py."""
        tracker = self.server.app.engine.trackers[game]
        try:
            data = json.loads(self.rfile.read(length)) if self.local() and 0 < length <= 65536 else None
        except ValueError:
            data = None
        if not tracker.allowed(data):
            self.close_connection = True
            return self.send({"error": "forbidden"}, 403)
        tracker.feed(data)
        self.send({"ok": True})


class Server(ThreadingHTTPServer):
    allow_reuse_address = False  # on Windows "reuse" would let two copies run side by side
    daemon_threads = True

    def server_bind(self):  # without the DNS lookup of the original
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = "localhost", self.server_address[1]


class Server6(Server):
    address_family = socket.AF_INET6
