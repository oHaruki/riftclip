import tempfile
import subprocess
import threading
import unittest
from collections import deque
from pathlib import Path
from unittest import mock

import numpy as np

from riftclip import capture
from riftclip.capture import AMD, NVIDIA, RATE, MatchFile, Ring, Video, to_stereo, visible_window, ways_to_record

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
        video.list, video.segments, video.proc = video.folder / "list.csv", deque(), mock.Mock(poll=lambda: None)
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


class Cards(unittest.TestCase):
    def test_the_card_that_shows_the_game_records_it(self):
        self.assertEqual(ways_to_record(0, [NVIDIA]), [("nvenc", False), ("nvenc", True)])
        self.assertEqual(ways_to_record(0, [AMD]), [("amf", False), ("amf", True)])
        self.assertEqual(ways_to_record(0, [AMD, NVIDIA]), [("amf", False), ("amf", True), ("nvenc", True)])
        self.assertEqual(ways_to_record(0, [0x8086, AMD]), [("amf", True)])
        self.assertEqual(ways_to_record(0, [0x8086, 0x1414]), [])

    def start(self, works):
        """Which ways are tried when only `works` does not give up."""
        tried = []

        def spawn(args, **_):
            args = [str(a) for a in args]
            way = ("amf" if "h264_amf" in args else "nvenc", "hwdownload" in args[args.index("-filter_complex") + 1])
            tried.append(way)
            return mock.Mock(wait=mock.Mock(side_effect=subprocess.TimeoutExpired("", 2) if way == works else None))
        with mock.patch.object(capture, "spawn", spawn), \
             mock.patch.object(capture, "locate", lambda _: ((0, 0, 0, 0, 1920, 1080), ways_to_record(0, [AMD]))):
            Video(Path(tempfile.mkdtemp()), 1, 60, 12)
        return tried

    def test_falls_back_and_remembers(self):
        with mock.patch.dict(Video.proven, clear=True):
            self.assertEqual(self.start(("amf", True)), [("amf", False), ("amf", True)])
            self.assertEqual(self.start(("amf", True)), [("amf", True)])
        with mock.patch.dict(Video.proven, clear=True), self.assertRaises(RuntimeError):
            self.start(None)


class Match(unittest.TestCase):
    def record(self):
        folder = Path(tempfile.mkdtemp())
        ring = Ring(60)
        ring.t0 = T0
        video = mock.Mock(origin=T0, lock=threading.Lock(), segments=[])
        for i in range(10):
            (folder / f"{i}.ts").write_bytes(b"%d" % i)
            video.segments.append((folder / f"{i}.ts", float(i), i + 1.0))
        full = MatchFile(folder, mock.Mock(rings={"desktop": ring}))
        full.add(video, [(T0 + 4.5, T0 + 5.5)], T0 + 9)  # covered from 4 to 6
        return full, folder

    def test_segments_are_kept_without_the_covered_ones(self):
        full, folder = self.record()
        for i in range(10):
            (folder / f"{i}.ts").unlink()  # the buffer moves on
        self.assertEqual([p[0].read_bytes() for p in full.parts], [b"0", b"1", b"2", b"3", b"6", b"7", b"8"])
        self.assertEqual((full.seconds, full.position(T0 + 2.5), full.position(T0 + 5), full.position(T0 + 6.5)), (7, 2.5, 4, 4.5))
        self.assertEqual(full.pcm["desktop"].tell(), 7 * RATE * 4)
        listed = full.listing().splitlines()
        self.assertEqual([x for x in listed if x.startswith("duration")], ["duration 4.000000", "duration 3.000000"])
        self.assertEqual(listed[0].count("|"), 3)
        full.wipe()
        self.assertEqual(list(folder.iterdir()), [])

    def test_trim(self):
        full, _ = self.record()
        self.assertEqual(full.trim(T0 + 2, T0 + 7), 2)
        self.assertEqual((full.seconds, full.position(T0 + 2), full.position(T0 + 6)), (3, 0, 2))
        self.assertEqual((full.trim(float("inf"), float("inf")), full.seconds), (0, 0))
        full.wipe()
