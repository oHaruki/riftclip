import tempfile
import threading
import unittest
from collections import deque
from pathlib import Path

import numpy as np

from riftclip.capture import RATE, Ring, Video, to_stereo, visible_window

T0 = 1_000_000.0


class Sound(unittest.TestCase):
    def test_silence_gap_keeps_time(self):
        ring = Ring(10)
        ring.t0 = T0
        tone = np.full((480, 2), 1000, np.int16)
        for i in range(100):
            ring.write(tone, T0 + 1 + (i + 1) * .01)
        for i in range(100):
            ring.write(tone, T0 + 5 + (i + 1) * .01)
        got = ring.read(T0, T0 + 7)[:, 0] > 0
        self.assertAlmostEqual(np.argmax(got) / RATE, 1, delta=.02)
        self.assertFalse(got[int(2.1 * RATE):int(4.9 * RATE)].any())
        self.assertAlmostEqual((np.argmax(got[3 * RATE:]) / RATE) + 3, 5, delta=.02)

    def test_wraps_around(self):
        ring = Ring(1)
        ring.t0, sound = T0, np.arange(3 * RATE * 2).astype(np.int16).reshape(-1, 2)
        for i in range(0, len(sound), 441):  # does not divide the ring evenly
            part = sound[i:i + 441]
            ring.write(part, T0 + (i + len(part)) / RATE)
        self.assertTrue((ring.read(T0 + 2.25, T0 + 2.75) == sound[int(2.25 * RATE):int(2.75 * RATE)]).all())
        self.assertFalse(ring.read(T0 + 1, T0 + 1.5).any())  # overwritten long ago

    def test_formats(self):
        self.assertEqual(to_stereo(np.zeros(441 * 8, np.int16).tobytes(), 8, 44100).shape, (480, 2))


class Segments(unittest.TestCase):
    def test_list_is_read_piece_by_piece(self):
        video = Video.__new__(Video)
        video.folder, video.fps = Path(tempfile.mkdtemp()), 60
        video.list, video.segments = video.folder / "list.csv", deque()
        video.origin, video._read, video.lock = None, 0, threading.Lock()
        for i in range(4):
            (video.folder / f"{i}.ts").write_bytes(b"x")
        video.poll()  # not there yet
        with open(video.list, "ab", buffering=0) as f:
            for new, count in ((b"0.ts,0.0,1.0\n1.ts,1.0,2.0\n2.ts,2", 2), (b".0,3.0\n", 3), (b"", 3), (b"3.ts,3.0,4.0\r\n", 4)):
                f.write(new)
                video.poll()
                self.assertEqual(len(video.segments), count)
        self.assertEqual([s[1:] for s in video.segments], [(i, i + 1) for i in range(4)])


class Covered(unittest.TestCase):
    def test_covered_moments_are_cut(self):
        self.assertEqual(visible_window(0, 30, 20, [(5, 10)]), (10, 30))
        self.assertEqual(visible_window(0, 30, 20, [(25, None)]), (0, 25))
        self.assertIsNone(visible_window(0, 30, 20, [(15, 22)]))
