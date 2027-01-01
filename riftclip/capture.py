"""Rolling screen + sound recording. Never touches the game process: it films the monitor."""
import bisect
import ctypes
import os
import shutil
import subprocess
import threading
import time
from collections import deque
from ctypes import wintypes
from pathlib import Path

import numpy as np
import pyaudiowpatch as pyaudio
import win32api
import win32con
import win32gui
import win32job

BUFFER_SECONDS = 180
GROUP = 300  # segments ffmpeg opens at once
RATE = 48000
NO_WINDOW = subprocess.CREATE_NO_WINDOW


def find_ffmpeg():
    """PATH first; a fresh winget install may not be on it yet."""
    found = shutil.which("ffmpeg")
    if found:
        return found
    winget = Path(os.environ["LOCALAPPDATA"]) / "Microsoft/WinGet/Packages"
    return str(next(winget.glob("Gyan.FFmpeg*/**/bin/ffmpeg.exe"), "ffmpeg"))


FFMPEG = find_ffmpeg()

# children die with us, otherwise a killed app leaves ffmpeg recording forever
_job = win32job.CreateJobObject(None, "")
_info = win32job.QueryInformationJobObject(_job, win32job.JobObjectExtendedLimitInformation)
_info["BasicLimitInformation"]["LimitFlags"] = win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
win32job.SetInformationJobObject(_job, win32job.JobObjectExtendedLimitInformation, _info)


def spawn(args, low=False, **kw):
    flags = NO_WINDOW | (subprocess.BELOW_NORMAL_PRIORITY_CLASS if low else 0)
    proc = subprocess.Popen([str(a) for a in args], creationflags=flags, **kw)
    win32job.AssignProcessToJobObject(_job, int(proc._handle))
    return proc


def run(args, timeout=120):
    args = [FFMPEG, *args]
    proc = spawn(args, low=True, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        out, err = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        proc.kill()
        raise RuntimeError("ffmpeg got stuck")
    if proc.returncode:
        raise RuntimeError(err.decode("utf-8", "replace")[-600:])
    return out


# ---- which DXGI adapter/output shows a window -------------------------------------------------

class _Guid(ctypes.Structure):
    _fields_ = [("a", ctypes.c_uint32), ("b", ctypes.c_uint16), ("c", ctypes.c_uint16), ("d", ctypes.c_ubyte * 8)]


class _OutputDesc(ctypes.Structure):
    _fields_ = [("name", ctypes.c_wchar * 32), ("rect", wintypes.RECT), ("attached", wintypes.BOOL),
                ("rotation", ctypes.c_uint), ("monitor", ctypes.c_void_p)]


def _call(obj, slot, *args):
    table = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    types = [ctypes.c_void_p] + [type(a) if isinstance(a, ctypes._SimpleCData) else ctypes.c_void_p for a in args]
    return ctypes.WINFUNCTYPE(ctypes.c_long, *types)(table[slot])(obj, *args)


class _AdapterDesc(ctypes.Structure):
    _fields_ = [("name", ctypes.c_wchar * 128), ("vendor", ctypes.c_uint), ("device", ctypes.c_uint), ("subsys", ctypes.c_uint),
                ("revision", ctypes.c_uint), ("memory", ctypes.c_size_t * 3), ("luid", ctypes.c_int64)]


def dxgi_outputs():
    """([(adapter index, output index, device name)], [vendor of every adapter])"""
    factory = ctypes.c_void_p()
    iid = _Guid(0x770AAE78, 0xF26F, 0x4DBA, (ctypes.c_ubyte * 8)(0xA8, 0x29, 0x25, 0x3C, 0x83, 0xD1, 0xB3, 0x87))
    if ctypes.windll.dxgi.CreateDXGIFactory1(ctypes.byref(iid), ctypes.byref(factory)) != 0:
        return [], []
    found, vendors, a = [], [], 0
    while True:
        adapter = ctypes.c_void_p()
        if _call(factory, 7, ctypes.c_uint(a), ctypes.byref(adapter)) != 0:  # EnumAdapters
            break
        about = _AdapterDesc()
        _call(adapter, 8, ctypes.byref(about))  # GetDesc
        vendors.append(about.vendor)
        o = 0
        while True:
            output = ctypes.c_void_p()
            if _call(adapter, 7, ctypes.c_uint(o), ctypes.byref(output)) != 0:  # EnumOutputs
                break
            desc = _OutputDesc()
            _call(output, 7, ctypes.byref(desc))  # GetDesc
            found.append((a, o, desc.name))
            _call(output, 2)
            o += 1
        _call(adapter, 2)
        a += 1
    _call(factory, 2)
    return found, vendors


NVIDIA, AMD = 0x10DE, 0x1002
CODECS = {NVIDIA: "nvenc", AMD: "amf"}


def ways_to_record(adapter, vendors):
    """[(encoder, whether frames go through memory)], best first. The card that shows the game encodes it, so a frame never leaves it.

    Some AMD drivers refuse the captured frames (SubmitInput error 18), a laptop may show the game with a chip that has no
    encoder here. Then every frame takes the way through memory.
    """
    own = CODECS.get(vendors[adapter])
    others = [CODECS[v] for v in dict.fromkeys(vendors) if v in CODECS and CODECS[v] != own]
    return ([(own, False), (own, True)] if own else []) + [(codec, True) for codec in others]


def encoder(codec, fps, mbps):
    """A key frame every second, because the recording is cut there."""
    rate = ["-b:v", f"{mbps}M", "-maxrate", f"{mbps * 3 // 2}M", "-bufsize", f"{mbps * 2}M", "-bf", "0", "-g", fps]
    if codec == "nvenc":
        return ["-c:v", "h264_nvenc", "-preset", "p4", "-tune", "ll", "-profile:v", "high", "-rc", "vbr", *rate,
                "-forced-idr", "1", "-force_key_frames", "expr:gte(t,n_forced)"]
    # older cards fail with ultralowlatency; ffmpeg 7 cannot force key frames here, the fixed distance is enough.
    # every segment has to start with the headers, the card only writes them once
    return ["-c:v", "h264_amf", "-usage", "lowlatency", "-quality", "balanced", "-profile:v", "high", "-rc", "vbr_peak", *rate,
            "-bsf:v", "dump_extra=freq=keyframe"]


def locate(hwnd):
    """(adapter, output, x, y, w, h) of the game picture on its monitor, and the ways to record it."""
    monitor = win32api.MonitorFromWindow(hwnd, win32con.MONITOR_DEFAULTTONEAREST)
    info = win32api.GetMonitorInfo(monitor)
    ml, mt, mr, mb = info["Monitor"]
    _, _, w, h = win32gui.GetClientRect(hwnd)
    x, y = win32gui.ClientToScreen(hwnd, (0, 0))
    left, top = max(x, ml), max(y, mt)
    w, h = min(x + w, mr) - left, min(y + h, mb) - top
    if w < 320 or h < 240:
        raise RuntimeError("The game window is not visible")
    outputs, vendors = dxgi_outputs()
    for adapter, output, name in outputs:
        if name == info["Device"]:
            return (adapter, output, left - ml, top - mt, w & ~1, h & ~1), ways_to_record(adapter, vendors)
    raise RuntimeError("The monitor showing the game was not found")


def is_covered(hwnd):
    """True when another window hides a good part of the game (alt-tab, browser on top...)."""
    if not win32gui.IsWindow(hwnd) or win32gui.IsIconic(hwnd):
        return True
    _, _, w, h = win32gui.GetClientRect(hwnd)
    if w < 320 or h < 240:
        return True
    x, y = win32gui.ClientToScreen(hwnd, (0, 0))
    misses = 0
    for i in range(6):
        for j in range(6):
            point = (int(x + w * (i + .5) / 6), int(y + h * (j + .5) / 6))
            top = win32gui.WindowFromPoint(point)
            misses += win32gui.GetAncestor(top, win32con.GA_ROOT) != hwnd if top else 1
    return misses > 3  # small overlays are fine


def visible_window(start, end, anchor, hidden):
    """Cut start/end so no moment where another window covered the game ends up in the clip.

    hidden = [(from, to or None while still covered)]. None if the highlight itself was covered.
    """
    for a, b in hidden:
        b = float("inf") if b is None else b
        if a <= anchor <= b:
            return None
        if b < anchor:
            start = max(start, b)
        else:
            end = min(end, a)
    return (start, end) if end - start >= 2 else None


# ---- video ------------------------------------------------------------------------------------

class Video:
    """ffmpeg writing 1 s segments; old ones are deleted all the time."""
    proven = {}  # adapter -> the way that worked on it

    def __init__(self, folder: Path, hwnd, fps, mbps):
        self.folder, self.fps, self.mbps, self.hwnd = folder, fps, mbps, hwnd
        self.tag = f"{int(time.time() * 1000)}"
        self.segments = deque()  # (path, start, end) in stream time
        self.origin = None       # wall clock of stream time 0
        self.lock = threading.Lock()
        self.log = folder / f"{self.tag}.log"
        self.list = folder / f"{self.tag}.csv"
        self.place, ways = locate(hwnd)
        if not ways:
            raise RuntimeError("Recording needs an NVIDIA or AMD graphics card")
        self._choose(ways)

    def _choose(self, ways):
        """An encoder that cannot do it gives up within a moment, then it is the next one's turn."""
        known = self.proven.get(self.place[0])
        if known in ways:
            self._start(*known)
            return
        for way in ways:
            self._start(*way)
            try:
                self.proc.wait(2)
            except subprocess.TimeoutExpired:
                self.proven[self.place[0]] = way
                return
        raise RuntimeError(f"The graphics card could not record: {self.error()}")

    def _start(self, codec, memory):
        adapter, output, x, y, w, h = self.place
        grab = (f"ddagrab=output_idx={output}:framerate={self.fps}:draw_mouse=1:"
                f"offset_x={x}:offset_y={y}:video_size={w}x{h}")
        if memory:  # ffmpeg 8 hands over the colours as they are, older ones convert them here
            grab += ",hwdownload,format=bgra,scale=out_color_matrix=bt709:out_range=tv:flags=fast_bilinear"
        with open(self.log, "wb") as log:
            self.proc = spawn([
                FFMPEG, "-hide_banner", "-loglevel", "warning", "-nostats", "-y",
                "-init_hw_device", f"d3d11va=d:{adapter}", "-filter_complex", grab,
                *encoder(codec, self.fps, self.mbps),
                "-f", "segment", "-segment_time", "1", "-segment_format", "mpegts",
                "-segment_list", self.list, "-segment_list_type", "csv",
                self.folder / f"{self.tag}_%06d.ts",
            ], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=log)
        self._read = 0

    def alive(self):
        return self.proc.poll() is None

    def poll(self):
        """Pick up finished segments, drop the ones that left the buffer."""
        if self.origin is None and not self.alive():
            self.proven.pop(self.place[0], None)  # it stopped working, look for another way
        try:
            with open(self.list, "rb") as f:  # only what is new, the list grows for the whole match
                f.seek(self._read)
                new = f.read()
        except OSError:
            return
        new = new[:new.rfind(b"\n") + 1]  # the last line may be half written
        self._read += len(new)
        with self.lock:
            for line in new.decode("utf-8").splitlines():
                name, start, end = line.strip().rsplit(",", 2)
                path = self.folder / Path(name).name
                try:
                    closed = path.stat().st_mtime
                except OSError:
                    continue
                # a segment is closed the moment its successor starts, so the earliest
                # (close - end) is the wall clock of the first frame plus one frame of delay
                origin = closed - float(end) - 1 / self.fps
                self.origin = origin if self.origin is None else min(self.origin, origin)
                self.segments.append((path, float(start), float(end)))
            while self.segments and self.segments[-1][2] - self.segments[0][1] > BUFFER_SECONDS:
                self.segments[0][0].unlink(missing_ok=True)
                self.segments.popleft()

    def pick(self, start, end):
        """Segments lying fully inside [start, end] (wall clock)."""
        with self.lock:
            if self.origin is None:
                return [], 0, 0
            inside = [(p, self.origin + a, self.origin + b) for p, a, b in self.segments
                      if self.origin + a >= start and self.origin + b <= end]
        if not inside:
            return [], 0, 0
        return [p for p, _, _ in inside], inside[0][1], inside[-1][2]

    def covers(self, moment):
        with self.lock:
            return bool(self.segments) and self.origin + self.segments[0][1] <= moment

    def end(self):
        with self.lock:
            return self.origin + self.segments[-1][2] if self.segments else 0

    def stop(self):
        if self.alive():
            try:
                self.proc.stdin.write(b"q")
                self.proc.stdin.flush()
                self.proc.wait(5)
            except (OSError, subprocess.TimeoutExpired):
                self.proc.kill()
        self.poll()

    def error(self):
        try:
            return self.log.read_text("utf-8", "replace").strip()[-300:]
        except OSError:
            return ""

    def wipe(self):
        for f in self.folder.glob(f"{self.tag}*"):
            try:
                f.unlink()
            except OSError:
                pass


# ---- sound ------------------------------------------------------------------------------------

class Ring:
    """The last minutes of stereo sound in memory, addressed by wall clock."""

    def __init__(self, seconds=BUFFER_SECONDS):
        self.size = seconds * RATE
        self.data = np.zeros((self.size, 2), np.int16)
        self.t0 = time.time()
        self.pos = 0          # samples written since t0
        self.last = 0.0
        self.lock = threading.Lock()

    def write(self, chunk, now):
        n = len(chunk)
        with self.lock:
            should = int((now - self.t0) * RATE) - n
            # Windows sends nothing while the PC is silent; fill that gap with silence
            quiet = now - self.last > n / RATE + 0.06
            if should > self.pos and (quiet or should - self.pos > RATE // 10):
                self._put(np.zeros((min(should - self.pos, self.size), 2), np.int16), should)
            self.last = now
            self._put(chunk, self.pos + n)

    def _put(self, chunk, new_pos):
        at = (new_pos - len(chunk)) % self.size
        first = min(len(chunk), self.size - at)
        self.data[at:at + first] = chunk[:first]
        self.data[:len(chunk) - first] = chunk[first:]
        self.pos = new_pos

    def read(self, start, end):
        a = int(round((start - self.t0) * RATE))
        n = int(round((end - start) * RATE))
        out = np.zeros((n, 2), np.int16)
        with self.lock:
            low, high = max(a, self.pos - self.size, 0), min(a + n, self.pos)
            if high > low:
                at, n = low % self.size, high - low
                first = min(n, self.size - at)
                out[low - a:low - a + first] = self.data[at:at + first]
                out[low - a + first:high - a] = self.data[:n - first]
        return out


def to_stereo(raw, channels, rate):
    x = np.frombuffer(raw, np.int16).reshape(-1, channels)
    if channels == 1:
        x = np.repeat(x, 2, axis=1)
    elif channels > 2:  # FL FR FC LFE BL BR (SL SR): fold centre and surrounds down
        f = x.astype(np.float32)
        left, right = f[:, 0], f[:, 1]
        if channels >= 6:
            left = left + .7 * f[:, 2] + .7 * f[:, 4::2].sum(1)
            right = right + .7 * f[:, 2] + .7 * f[:, 5::2].sum(1)
        x = np.clip(np.stack([left, right], 1), -32768, 32767).astype(np.int16)
    if rate != RATE:
        n = round(len(x) * RATE / rate)
        at = np.arange(n) * rate / RATE
        x = np.stack([np.interp(at, np.arange(len(x)), x[:, c]) for c in (0, 1)], 1).astype(np.int16)
    return x


class Audio:
    def __init__(self, mic):
        self.rings = {"desktop": Ring()}
        if mic:
            self.rings["mic"] = Ring()
        self.error = ""
        self.closing = threading.Event()
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def _run(self):
        while not self.closing.is_set():
            pa, streams = pyaudio.PyAudio(), []
            try:
                for name, ring in self.rings.items():
                    api = pa.get_host_api_info_by_type(pyaudio.paWASAPI)
                    dev = (pa.get_default_wasapi_loopback() if name == "desktop"
                           else pa.get_device_info_by_index(api["defaultInputDevice"]))
                    streams.append(self._open(pa, dev, ring))
                self.error = ""
                while not self.closing.wait(1):
                    if not all(s.is_active() for s in streams):
                        break  # headset unplugged: reopen on the new default device
            except Exception as e:
                self.error = f"Sound: {e}"
                self.closing.wait(3)
            finally:
                for s in streams:
                    try:
                        s.close()
                    except OSError:
                        pass
                pa.terminate()

    @staticmethod
    def _open(pa, dev, ring):
        channels, rate = int(dev["maxInputChannels"]), int(dev["defaultSampleRate"])

        def on_data(raw, _frames, _info, _status):
            ring.write(to_stereo(raw, channels, rate), time.time())
            return None, pyaudio.paContinue

        return pa.open(format=pyaudio.paInt16, channels=channels, rate=rate, input=True,
                       input_device_index=dev["index"], frames_per_buffer=rate // 100, stream_callback=on_data)

    def stop(self):
        self.closing.set()
        self.thread.join(5)


# ---- the whole match -------------------------------------------------------------------------

class MatchFile:
    """Collects finished segments on disk. Covered moments (alt-tab) are left out.

    A kept segment is a second name for the same file, so nothing is copied while the game runs.
    """

    def __init__(self, folder: Path, audio: Audio):
        self.base = folder / f"match_{int(time.time() * 1000)}"
        self.audio = audio
        self.parts = []      # (file, wall clock of its start, position in the recording, seconds)
        self.seen = {}       # video -> stream time up to which segments were handled
        self.last = None     # (video, stream end) of the newest kept segment
        self.seconds = 0.0
        self.pcm = {name: open(f"{self.base}.{name}.pcm", "wb") for name in audio.rings}

    def add(self, video, hidden, until):
        """Take over everything that ended before `until`."""
        with video.lock:
            if video.origin is None:
                return
            done = self.seen.get(video, -1)
            fresh = [(p, a, b, video.origin) for p, a, b in video.segments if a > done and video.origin + b <= until]
        for path, a, b, origin in fresh:
            self.seen[video] = a
            start, end = origin + a, origin + b
            if any(h < end and (t is None or t > start) for h, t in hidden):
                continue
            wall = self.parts[-1][1] + self.parts[-1][3] if self.last == (video, a) else start
            file = Path(f"{self.base}_{len(self.parts):06d}.ts")
            try:
                os.link(path, file)
            except OSError:  # a disk without that feature
                shutil.copyfile(path, file)
            self.parts.append((file, wall, self.seconds, b - a))
            self.seconds += b - a
            for name, ring in self.audio.rings.items():
                # whole samples, counted from the start so nothing adds up over an hour
                have = self.pcm[name].tell() // 4
                want = round(self.seconds * RATE)
                self.pcm[name].write(ring.read(wall, wall + (want - have) / RATE).tobytes())
            self.last = (video, b)

    def trim(self, since, until):
        """Some games only tell afterwards when the match began or ended."""
        kept = [p for p in self.parts if p[1] + p[3] > since and p[1] < until]
        skip = kept[0][2] if kept else 0.0
        self.parts = [(f, wall, at - skip, length) for f, wall, at, length in kept]
        self.seconds = self.parts[-1][2] + self.parts[-1][3] if kept else 0.0
        return skip

    def position(self, wall):
        """Second in the finished video for a wall clock moment."""
        i = bisect.bisect_right(self.parts, wall, key=lambda p: p[1]) - 1
        if i < 0:
            return 0.0
        _, start, at, length = self.parts[i]
        return at + min(wall - start, length)

    def close(self):
        for f in self.pcm.values():
            f.close()

    def listing(self):
        """For ffmpeg: groups of segments that belong together. Opening every one on its own would take minutes."""
        groups, after = [], None
        for file, wall, _, length in self.parts:
            if after is None or abs(wall - after) > .001 or len(groups[-1][0]) >= GROUP:
                groups.append([[], 0.0])
            groups[-1][0].append(file.as_posix())
            groups[-1][1] += length
            after = wall + length
        return "".join(f"file {quoted('concat:' + '|'.join(files))}\nduration {seconds:.6f}\n" for files, seconds in groups)

    def finish(self, out: Path, thumb: Path, skip=0.0):
        """`skip` is what trim() cut off at the start, the sound still has it."""
        self.close()
        listing, temp = Path(f"{self.base}.txt"), out.with_suffix(".part.mp4")
        try:
            listing.write_text(self.listing(), "utf-8")
            args = ["-v", "error", "-y", "-protocol_whitelist", "file,concat", "-f", "concat", "-safe", "0", "-i", listing]
            args += sound_args([f"{self.base}.{name}.pcm" for name in self.pcm], skip)
            run([*args, "-t", f"{self.seconds:.6f}", temp], timeout=1800)
            temp.replace(out)
            make_thumb(out, self.seconds / 2, thumb)
        finally:
            temp.unlink(missing_ok=True)
            self.wipe()
        return self.seconds

    def wipe(self):
        self.close()
        for f in self.base.parent.glob(f"{self.base.name}*"):
            f.unlink(missing_ok=True)


# ---- putting a clip together ------------------------------------------------------------------

def make_thumb(video, at, out):
    run(["-v", "error", "-y", "-ss", f"{at:.2f}", "-i", video, "-frames:v", 1, "-vf", "scale=960:-2", "-q:v", 4, out])


def make_preview(video, length, out):
    """Small silent loop for hovering over a highlight; it stays here after the upload (about 1 MB)."""
    start = max(0, length - 11)
    try:
        run(["-v", "error", "-y", "-ss", f"{start:.2f}", "-t", 10, "-i", video, "-an", "-vf", "scale=640:-2,fps=30",
             "-c:v", "libx264", "-preset", "veryfast", "-b:v", "900k", "-pix_fmt", "yuv420p", "-movflags", "+faststart", out])
    except (RuntimeError, OSError):
        out.unlink(missing_ok=True)  # the clip itself is fine without it


def quoted(path):
    """For ffmpeg's lists; a Windows user may be called O'Brien."""
    return "'" + path.replace("'", "'\\''") + "'"


def sound_args(files, skip=0.0):
    """Video copied from input 0, the raw sound files mixed to one AAC track."""
    args = []
    for f in files:
        args += ["-f", "s16le", "-ar", RATE, "-ac", 2, "-ss", f"{skip:.6f}", "-i", f]
    if len(files) > 1:
        args += ["-filter_complex", "[1:a][2:a]amix=inputs=2:normalize=0[a]", "-map", "0:v", "-map", "[a]"]
    else:
        args += ["-map", "0:v", "-map", "1:a"]
    return [*args, "-c:v", "copy", "-c:a", "aac", "-b:a", "192k"]


def make_clip(video: Video, audio: Audio, start, end, out: Path, thumb: Path):
    """Copy the segments and add the sound. Returns the length in seconds."""
    paths, begin, stop = video.pick(start, end)
    if stop - begin < 2:
        raise RuntimeError("Nothing was recorded for that yet")
    work = out.with_suffix("")
    listing, temp = work.with_suffix(".txt"), work.with_suffix(".part.mp4")
    sounds = []
    try:
        listing.write_text("".join(f"file {quoted(p.as_posix())}\n" for p in paths), "utf-8")
        args = ["-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", listing]
        for name, ring in audio.rings.items():
            raw = work.with_suffix(f".{name}.pcm")
            raw.write_bytes(ring.read(begin, stop).tobytes())
            sounds.append(raw)
        run([*args, *sound_args(sounds), "-movflags", "+faststart", temp])
        temp.replace(out)
        make_thumb(out, (stop - begin) / 2, thumb)
        make_preview(out, stop - begin, thumb.with_suffix(".mp4"))
    finally:
        for f in (listing, temp, *sounds):
            f.unlink(missing_ok=True)
    return stop - begin
