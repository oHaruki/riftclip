import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from riftclip import youtube


class ClientFile(unittest.TestCase):
    def test_name_of_the_download_is_fine(self):
        folder = Path(tempfile.mkdtemp())
        with mock.patch.object(youtube, "DATA", folder):
            yt = youtube.YouTube(None, None, 1)
            self.assertIsNone(yt.client())
            (folder / "client_secret_1-a.apps.googleusercontent.com.json").write_text(json.dumps({"installed": {"client_id": "download"}}))
            self.assertEqual(yt.client()["client_id"], "download")
            (folder / "client_secret.json").write_text(json.dumps({"installed": {"client_id": "own"}}))
            self.assertEqual(yt.client()["client_id"], "own")

    def test_file_from_the_guide(self):
        folder = Path(tempfile.mkdtemp())
        with mock.patch.object(youtube, "DATA", folder):
            yt = youtube.YouTube(None, None, 1)
            good = {"client_id": "a", "client_secret": "b"}
            for wrong in (None, "", "[]", "{}", "[1]", '{"installed": 1}', '{"installed": {"client_id": "a"}}', json.dumps({"web": good})):
                self.assertRaises(ValueError, yt.save_client, wrong)
            self.assertIsNone(yt.client())
            yt.save_client(json.dumps({"installed": good}))
            self.assertEqual(yt.client(), good)
            yt.save_client(json.dumps({"installed": {**good, "client_id": "new"}}))
            self.assertEqual(yt.client()["client_id"], "new")
            self.assertTrue((folder / "client_secret.json.bak").exists())
            yt.token = {"refresh": "x"}
            self.assertRaises(ValueError, yt.save_client, json.dumps({"installed": good}))
