"""The app window and the tray icon.

The window is a process of its own: closing it frees its memory, the recorder keeps running.
"""
import ctypes
import os
import subprocess
import sys
import threading
import time
import traceback
from pathlib import Path

import win32api
import win32con
import win32event
import win32gui

TITLE = "riftclip"
HERE = Path(__file__).parent
ICON = HERE / "assets" / "riftclip.ico"


def own_command():
    if getattr(sys, "frozen", False):
        return [sys.executable]
    return [str(Path(sys.executable).with_name("pythonw.exe")), str(HERE / "__main__.py")]


_held = []


def claim(name):
    """True for the first process that asks; Windows frees the name when that process ends."""
    mutex = win32event.CreateMutex(None, False, name)
    if win32api.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
        return False
    _held.append(mutex)
    return True


def _find():
    found = []

    def check(hwnd, _):
        if win32gui.GetWindowText(hwnd) == TITLE and win32gui.GetClassName(hwnd).startswith("WindowsForms"):
            found.append(hwnd)
    win32gui.EnumWindows(check, None)
    return found[0] if found else None


def show_window():
    hwnd = _find()
    if not hwnd:
        env = {**os.environ, "PYINSTALLER_RESET_ENVIRONMENT": "1"}
        subprocess.Popen([*own_command(), "--window"], env=env)
        return
    if win32gui.IsIconic(hwnd):
        win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
    elif not win32gui.IsWindowVisible(hwnd):
        win32gui.ShowWindow(hwnd, win32con.SW_SHOW)
    try:
        win32gui.SetForegroundWindow(hwnd)
    except win32gui.error:
        pass  # Windows may refuse to steal the focus


def close_window():
    hwnd = _find()
    if hwnd:
        win32gui.PostMessage(hwnd, win32con.WM_CLOSE, 0, 0)


def _dark_frame():
    """Title bar in the colour of the app instead of white."""
    hwnd = _find()
    for attribute, value in ((20, 1), (35, 0x171616)):  # dark mode, caption colour (BGR, Windows 11)
        value = ctypes.c_int(value)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, attribute, ctypes.byref(value), 4)


def _to_tray(window):
    """Minimising leaves the taskbar; the tray icon brings the window back as it was."""
    win32gui.ShowWindow(_find(), win32con.SW_HIDE)
    window.evaluate_js("if (page === 'watch' && playing) play(false)")
    _save_memory(window, True)


def _save_memory(window, on):
    """In the tray the page hands back what it can (about 80 MB), the game needs it more."""
    def apply():
        view = window.native.browser.webview.CoreWebView2
        view.MemoryUsageTargetLevel = type(view.MemoryUsageTargetLevel)(int(on))
    try:
        from System import Func, Type
        window.native.Invoke(Func[Type](apply))
    except Exception:
        traceback.print_exc()  # an older WebView2 cannot do this, nothing else depends on it


class PageApi:
    """What the page may ask of its window."""

    def __init__(self):
        self._full = False

    def fullscreen(self, on):
        import webview
        if bool(on) != self._full:
            self._full = bool(on)
            webview.windows[0].toggle_fullscreen()


def run_window(url):
    # it takes seconds until the window exists, impatient clicks start more of these
    if not claim(f"riftclip-window-{url.rsplit(':', 1)[-1].strip('/')}"):
        for _ in range(100):
            if _find():
                return show_window()
            time.sleep(0.1)
        return
    import webview
    window = webview.create_window(TITLE, url, js_api=PageApi(), width=1440, height=920, min_size=(960, 640), background_color="#161617")
    window.events.shown += _dark_frame
    window.events.minimized += lambda: _to_tray(window)
    window.events.restored += lambda: _save_memory(window, False)
    # keeps volume and downloaded artwork between starts
    data = Path(os.environ.get("RIFTCLIP_DATA") or Path(os.environ["LOCALAPPDATA"]) / "riftclip") / "window"
    webview.start(icon=str(ICON), private_mode=False, storage_path=str(data))


class Tray:
    MESSAGE = win32con.WM_USER + 20

    def __init__(self, on_quit, engine):
        self.on_quit, self.engine = on_quit, engine
        self.hwnd = None
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def _run(self):
        wc = win32gui.WNDCLASS()
        wc.lpszClassName, wc.hInstance = "riftclipTray", win32api.GetModuleHandle(None)
        restart = win32gui.RegisterWindowMessage("TaskbarCreated")
        wc.lpfnWndProc = {self.MESSAGE: self._click, win32con.WM_COMMAND: self._command,
                          win32con.WM_TIMER: self._tick, win32con.WM_DESTROY: self._destroy,
                          restart: lambda *a: self._icon(win32gui.NIM_ADD)}
        win32gui.RegisterClass(wc)
        self.hwnd = win32gui.CreateWindow("riftclipTray", "", 0, 0, 0, 0, 0, 0, 0, wc.hInstance, None)
        self.image = win32gui.LoadImage(0, str(ICON), win32con.IMAGE_ICON, 0, 0, win32con.LR_LOADFROMFILE | win32con.LR_DEFAULTSIZE)
        self.tip = ""
        self._icon(win32gui.NIM_ADD)
        ctypes.windll.user32.SetTimer(self.hwnd, 1, 3000, None)
        win32gui.PumpMessages()

    def _icon(self, how):
        self.tip = "riftclip: recording" if self.engine.in_game else self.engine.busy and f"riftclip: {self.engine.busy}" or "riftclip: waiting for a match"
        try:
            win32gui.Shell_NotifyIcon(how, (self.hwnd, 0, win32gui.NIF_ICON | win32gui.NIF_MESSAGE | win32gui.NIF_TIP,
                                            self.MESSAGE, self.image, self.tip))
        except win32gui.error:
            pass  # no taskbar yet (early autostart); TaskbarCreated adds it
        return 0

    def _tick(self, *_):
        return self._icon(win32gui.NIM_MODIFY)

    def _click(self, hwnd, _msg, _w, event):
        if event == win32con.WM_LBUTTONUP:
            show_window()
        elif event == win32con.WM_RBUTTONUP:
            menu = win32gui.CreatePopupMenu()
            win32gui.AppendMenu(menu, win32con.MF_STRING, 1, "Open")
            win32gui.AppendMenu(menu, win32con.MF_STRING, 2, "Quit")
            win32gui.SetForegroundWindow(hwnd)
            win32gui.TrackPopupMenu(menu, win32con.TPM_LEFTALIGN, *win32gui.GetCursorPos(), 0, hwnd, None)
            win32gui.PostMessage(hwnd, win32con.WM_NULL, 0, 0)
        return 0

    def _command(self, _hwnd, _msg, w, _l):
        show_window() if win32api.LOWORD(w) == 1 else self.on_quit()
        return 0

    def _destroy(self, *_):
        win32gui.Shell_NotifyIcon(win32gui.NIM_DELETE, (self.hwnd, 0))
        win32gui.PostQuitMessage(0)
        return 0

    def stop(self):
        if self.hwnd:
            win32gui.PostMessage(self.hwnd, win32con.WM_CLOSE, 0, 0)
            self.thread.join(3)
