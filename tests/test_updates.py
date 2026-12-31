import hashlib
import io
import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from riftclip import updates


class Newer(unittest.TestCase):
    def offer(self, tag, current="0.9.0", on=True):
        u = updates.Updates(SimpleNamespace(config={"check_updates": on}))
        u.latest = tag
        with mock.patch.object(updates, "__version__", current):
            return u.newer()

    def test_only_newer_versions_are_offered(self):
        self.assertEqual(self.offer("v0.10.0"), "0.10.0")  # not compared as text
        for tag in ("v0.9.0", "v0.8.9", "", "nightly", "v1.0.0-beta", "<b>9.9.9</b>"):
            self.assertEqual(self.offer(tag), "", tag)
        self.assertEqual(self.offer("v0.10.0", on=False), "")

    def test_a_failed_check_keeps_the_last_answer(self):
        u = updates.Updates(None)
        u.latest = "v1.0.0"
        for answer in ({"side_effect": updates.requests.ConnectionError}, {"return_value": SimpleNamespace(ok=False)},
                       {"return_value": SimpleNamespace(ok=True, json=lambda: [])}):
            with mock.patch.object(updates.requests, "get", **answer):
                u.check()
            self.assertEqual(u.latest, "v1.0.0")


class Install(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.source, self.target = self.root / "new", self.root / "app"
        for folder, text in ((self.source, "new"), (self.target, "old")):
            (folder / "_internal").mkdir(parents=True)
            (folder / "_internal" / f"{text}.dll").write_text(text)
            (folder / "riftclip.exe").write_text(text)
        (self.target / "holiday.jpg").write_text("mine")

    def files(self):
        return {f.relative_to(self.target).as_posix(): f.read_text() for f in self.target.rglob("*") if f.is_file()}

    def test_swap_keeps_other_files(self):
        updates.swap(self.source, self.target, 0)
        self.assertEqual(self.files(), {"_internal/new.dll": "new", "riftclip.exe": "new", "holiday.jpg": "mine"})
        self.assertFalse((self.target / updates.OLD).exists())

    def test_after_an_error_the_old_version_is_back(self):
        before = self.files()
        with mock.patch.object(updates.shutil, "copy2", side_effect=OSError("disk full")):
            self.assertRaises(OSError, updates.swap, self.source, self.target, 0)
        self.assertEqual(self.files(), before)
        with open(self.target / "riftclip.exe"):  # still running
            self.assertRaises(OSError, updates.swap, self.source, self.target, 0)
        self.assertEqual(self.files(), before)

    def fetch(self, digest=None, url=updates.DOWNLOADS + "v9/x-windows.zip", name="riftclip/riftclip.exe"):
        raw = io.BytesIO()
        with zipfile.ZipFile(raw, "w") as z:
            z.writestr(name, "x")
        raw = raw.getvalue()
        u = updates.Updates(None)
        u.asset = {"browser_download_url": url, "digest": digest or "sha256:" + hashlib.sha256(raw).hexdigest()}
        answer = mock.MagicMock(headers={"Content-Length": str(len(raw))}, iter_content=lambda _: [raw])
        answer.__enter__.return_value = answer
        with mock.patch.object(updates, "FOLDER", self.root / "update"), mock.patch.object(updates.requests, "get", return_value=answer):
            return u.fetch()

    def test_only_the_real_download_is_accepted(self):
        self.assertTrue(self.fetch().is_file())
        for wrong in ({"digest": "sha256:" + "0" * 64}, {"digest": "None"}, {"url": "https://evil.example/x-windows.zip"}, {"name": "other.exe"}):
            self.assertRaises(RuntimeError, self.fetch, **wrong)

    def test_from_source_the_page_opens(self):
        self.assertFalse(updates.Updates(None).install())
