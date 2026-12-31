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
