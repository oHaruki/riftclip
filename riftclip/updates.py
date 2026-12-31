"""Finds newer releases on GitHub and installs them.

The running program cannot replace itself. The new version is unpacked next to the settings and started from there with
--install: it waits for the old one to end, swaps the files and starts the result.
"""
import hashlib
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import traceback
import zipfile
from pathlib import Path

import requests
import win32api
import win32con
import win32event

from . import __version__
from .store import DATA

LATEST = os.environ.get("RIFTCLIP_RELEASES", "https://api.github.com/repos/oHaruki/riftclip/releases/latest")
PAGE = "https://github.com/oHaruki/riftclip/releases/latest"
DOWNLOADS = os.environ.get("RIFTCLIP_DOWNLOADS", "https://github.com/oHaruki/riftclip/releases/download/")
EVERY = 6 * 3600
FOLDER = DATA / "update"
EXE = "riftclip.exe"
OLD = "riftclip-old"  # the replaced files, until the new ones are in place


def numbers(tag):
    """'v1.10.2' -> (1, 10, 2); None for anything that is not a plain version."""
    m = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", str(tag))
    return tuple(map(int, m.groups())) if m else None


def installed():
    """The folder of the program, None when it runs from source."""
    return Path(sys.executable).parent if getattr(sys, "frozen", False) else None


def start_program(exe, *args):
    env = {k: v for k, v in os.environ.items() if not k.startswith("_PYI")}
    subprocess.Popen([str(exe), *args], cwd=exe.parent, env={**env, "PYINSTALLER_RESET_ENVIRONMENT": "1"})


class Updates:
    def __init__(self, store, engine=None, quit_app=None):
        self.store, self.engine, self.quit_app = store, engine, quit_app
        self.latest, self.asset = "", None
        self.status, self.error = "", ""  # what the button and the red bar say
        self.lock = threading.Lock()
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
                release = r.json()
                self.latest = str(release.get("tag_name", ""))
                self.asset = next((a for a in release.get("assets") or [] if str(a.get("name")).endswith("-windows.zip")), None)
        except (requests.RequestException, ValueError, AttributeError):
            pass  # offline: the next try is soon enough

    def start(self):
        self.thread.start()

    def stop(self):
        self.closing.set()

    def _run(self):
        wait = 10
        while not self.closing.wait(wait):
            if not self.status:
                shutil.rmtree(FOLDER, ignore_errors=True)  # left over from the last update
            wait = EVERY
            if self.store.config["check_updates"]:
                self.check()
            else:
                wait = 60  # switched on later: do not take hours to notice

    # -- installing

    def install(self):
        """Starts the update. False when only the download page can help."""
        if not installed() or not self.asset or not self.newer():
            return False
        with self.lock:
            if not self.status:
                self.status, self.error = "Downloading", ""
                threading.Thread(target=self._install, daemon=True).start()
        return True

    def _install(self):
        try:
            target = installed()
            probe = target / "riftclip-update-test"
            probe.mkdir()  # fails where Windows wants an administrator
            probe.rmdir()
            exe = self.fetch()
            while self.engine.in_game or self.engine.busy:
                self.status = "Updates after the match"
                if self.closing.wait(2):
                    return
            self.status = "Restarting"
            start_program(exe, "--install", str(target), str(os.getpid()))
            self.quit_app()
        except Exception as e:
            traceback.print_exc()
            self.status, self.error = "", f"The update did not work: {e}"

    def fetch(self):
        """Downloads and unpacks the release, returns its program."""
        url, digest = str(self.asset.get("browser_download_url")), str(self.asset.get("digest"))
        if not url.startswith(DOWNLOADS) or not digest.startswith("sha256:"):
            raise RuntimeError("the release looks wrong")
        shutil.rmtree(FOLDER, ignore_errors=True)
        FOLDER.mkdir(parents=True)
        file, seen, done = FOLDER / "new.zip", hashlib.sha256(), 0
        with requests.get(url, stream=True, timeout=30) as r, open(file, "wb") as f:
            r.raise_for_status()
            size = int(r.headers.get("Content-Length") or 0)
            for block in r.iter_content(1 << 18):
                if self.closing.is_set():
                    raise RuntimeError("riftclip was closed")
                f.write(block)
                seen.update(block)
                done += len(block)
                self.status = f"Downloading {done * 100 // size}%" if size else "Downloading"
        if seen.hexdigest() != digest[7:]:
            raise RuntimeError("the download is damaged")
        self.status = "Unpacking"
        with zipfile.ZipFile(file) as z:
            z.extractall(FOLDER)
        file.unlink()
        exe = FOLDER / "riftclip" / EXE
        if not exe.is_file():
            raise RuntimeError("the download is incomplete")
        return exe


def patiently(step, seconds=60):
    """Files stay locked for a moment after a program ends, and virus scanners like to look at new ones."""
    end = time.time() + seconds
    while True:
        try:
            return step()
        except OSError:
            if time.time() > end:
                raise
            time.sleep(0.5)


def swap(source, target, seconds=60):
    """Puts everything from source into target. Other files there stay, and after an error the old version is back."""
    old, moved, new = target / OLD, [], []
    if old.exists():
        patiently(lambda: shutil.rmtree(old), seconds)
    old.mkdir()
    try:
        for item in sorted(source.iterdir()):
            place = target / item.name
            if place.exists():
                patiently(lambda: place.rename(old / item.name), seconds)
                moved.append(item.name)
            new.append(place)
            shutil.copytree(item, place) if item.is_dir() else shutil.copy2(item, place)
    except OSError:
        for place in new:
            shutil.rmtree(place, ignore_errors=True) if place.is_dir() else place.unlink(missing_ok=True)
        for name in moved:
            patiently(lambda: (old / name).rename(target / name), seconds)
        old.rmdir()
        raise
    shutil.rmtree(old, ignore_errors=True)


def finish(target, pid):
    """Runs in the new version while it still lies in the update folder."""
    sys.stdout = sys.stderr = open(DATA / "update.log", "w", encoding="utf-8", buffering=1)
    target = Path(target)
    try:
        try:
            old = win32api.OpenProcess(win32con.SYNCHRONIZE, False, int(pid))
        except win32api.error:
            old = None  # already gone
        if old and win32event.WaitForSingleObject(old, 15 * 60 * 1000) != win32event.WAIT_OBJECT_0:
            raise RuntimeError("the old version did not end")
        swap(Path(sys.executable).parent, target)
        print("updated to", __version__)
    except Exception:
        traceback.print_exc()
    start_program(target / EXE)
