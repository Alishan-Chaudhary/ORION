"""Laptop adapters for Windows, macOS and Linux. Argument lists only, never shell strings.

Written without a real test machine for each system, so each one needs a first-run check.
"""
import os
import struct
import subprocess
import sys
import tempfile
import zlib

WIN_KEYS = {"enter": 0x0D, "backspace": 0x08, "esc": 0x1B, "tab": 0x09, "space": 0x20,
            "left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28}
MAC_KEYS = {"enter": "return", "backspace": "delete", "esc": "esc", "tab": "tab", "space": "space",
            "left": "arrow-left", "up": "arrow-up", "right": "arrow-right", "down": "arrow-down"}
X_KEYS = {"enter": "Return", "backspace": "BackSpace", "esc": "Escape", "tab": "Tab",
          "space": "space", "left": "Left", "up": "Up", "right": "Right", "down": "Down"}


def png_from_bgra(width, height, bgra):
    """Encode raw 32-bit BGRA pixels as a PNG, with nothing but zlib."""
    count = width * height
    rgb = bytearray(3 * count)
    rgb[0::3], rgb[1::3], rgb[2::3] = bgra[2::4], bgra[1::4], bgra[0::4]
    stride = 3 * width
    raw = b"".join(b"\0" + bytes(rgb[y * stride:(y + 1) * stride]) for y in range(height))

    def chunk(tag, data):
        body = tag + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 1)) + chunk(b"IEND", b""))


def _test_picture():
    w, h = 64, 36
    pixels = bytearray()
    for y in range(h):
        for x in range(w):
            pixels += bytes((x * 4 % 256, y * 7 % 256, 128, 255))
    return png_from_bgra(w, h, bytes(pixels))


class Laptop:
    def __init__(self, system=None, dry_run=False, run=None):
        self.system = system or {"win32": "windows", "darwin": "mac"}.get(sys.platform, "linux")
        self.dry_run = dry_run
        self._run = run or self._real_run

    @staticmethod
    def _real_run(argv, wait=True):
        try:
            if not wait:
                subprocess.Popen(argv)
                return b""
            return subprocess.run(argv, check=True, timeout=20, capture_output=True).stdout
        except FileNotFoundError:
            raise ValueError(f"'{argv[0]}' is not installed on this laptop.") from None
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
            raise ValueError(f"'{argv[0]}' did not work.") from None

    def run(self, argv, wait=True):
        return b"" if self.dry_run else self._run(argv, wait)

    def _need(self, *systems):
        if self.system not in systems:
            raise ValueError(f"That is not written for {self.system} yet.")

    # ----- everyday actions
    def open(self, argv):
        self.run(argv, wait=False)

    def lock(self):
        argv = {"windows": ["rundll32.exe", "user32.dll,LockWorkStation"],
                "mac": ["pmset", "displaysleepnow"],
                "linux": ["loginctl", "lock-session"]}[self.system]
        self.run(argv)

    def volume(self, direction):
        if self.system == "windows":
            if not self.dry_run:
                import ctypes
                key = {"mute": 0xAD, "down": 0xAE, "up": 0xAF}[direction]
                ctypes.windll.user32.keybd_event(key, 0, 0, 0)
                ctypes.windll.user32.keybd_event(key, 0, 2, 0)
        elif self.system == "mac":
            script = {"up": "set volume output volume ((output volume of (get volume settings)) + 10)",
                      "down": "set volume output volume ((output volume of (get volume settings)) - 10)",
                      "mute": "set volume output muted true"}[direction]
            self.run(["osascript", "-e", script])
        else:
            change = {"up": ["set-sink-volume", "@DEFAULT_SINK@", "+5%"],
                      "down": ["set-sink-volume", "@DEFAULT_SINK@", "-5%"],
                      "mute": ["set-sink-mute", "@DEFAULT_SINK@", "toggle"]}[direction]
            self.run(["pactl"] + change)

    # ----- screen
    def size(self):
        if self.system == "windows":
            import ctypes
            ctypes.windll.user32.SetProcessDPIAware()
            return ctypes.windll.user32.GetSystemMetrics(0), ctypes.windll.user32.GetSystemMetrics(1)
        if self.system == "mac":
            out = self.run(["osascript", "-e", 'tell application "Finder" to get bounds of window of desktop'])
            _, _, w, h = (int(v) for v in out.decode().split(","))
            return w, h
        w, h = (int(v) for v in self.run(["xdotool", "getdisplaygeometry"]).split())
        return w, h

    def screenshot(self, width=800):
        """A PNG of the whole screen, shrunk to `width` pixels across."""
        if self.dry_run:
            return _test_picture()
        if self.system == "windows":
            return self._windows_screenshot(width)
        if self.system == "mac":
            path = tempfile.mktemp(suffix=".png")
            try:
                self._run(["screencapture", "-x", "-t", "png", path])
                self._run(["sips", "--resampleWidth", str(width), path])
                with open(path, "rb") as f:
                    return f.read()
            finally:
                if os.path.exists(path):
                    os.remove(path)
        for argv in (["import", "-window", "root", "-resize", f"{width}x", "png:-"], ["grim", "-"]):
            try:
                data = self._run(argv)
                if data[:4] == b"\x89PNG":
                    return data
            except ValueError:
                continue
        raise ValueError("Install ImageMagick ('import') or grim to share the screen.")

    @staticmethod
    def _windows_screenshot(width):
        import ctypes
        user32, gdi32 = ctypes.windll.user32, ctypes.windll.gdi32
        user32.SetProcessDPIAware()
        w, h = user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)
        tw = min(width, w)
        th = h * tw // w

        class Header(ctypes.Structure):
            _fields_ = [("size", ctypes.c_uint32), ("width", ctypes.c_int32), ("height", ctypes.c_int32),
                        ("planes", ctypes.c_uint16), ("bits", ctypes.c_uint16),
                        ("compression", ctypes.c_uint32), ("image", ctypes.c_uint32),
                        ("xppm", ctypes.c_int32), ("yppm", ctypes.c_int32),
                        ("used", ctypes.c_uint32), ("important", ctypes.c_uint32)]

        screen = user32.GetDC(0)
        memory = gdi32.CreateCompatibleDC(screen)
        bitmap = gdi32.CreateCompatibleBitmap(screen, tw, th)
        gdi32.SelectObject(memory, bitmap)
        try:
            gdi32.SetStretchBltMode(memory, 4)
            gdi32.StretchBlt(memory, 0, 0, tw, th, screen, 0, 0, w, h, 0x00CC0020)
            header = Header(ctypes.sizeof(Header), tw, -th, 1, 32, 0, 0, 0, 0, 0, 0)
            buffer = ctypes.create_string_buffer(tw * th * 4)
            gdi32.GetDIBits(memory, bitmap, 0, th, buffer, ctypes.byref(header), 0)
            return png_from_bgra(tw, th, buffer.raw)
        finally:
            gdi32.DeleteObject(bitmap)
            gdi32.DeleteDC(memory)
            user32.ReleaseDC(0, screen)

    # ----- remote mouse and keyboard
    def move(self, dx, dy):
        if self.system == "windows":
            return self._win_mouse(0x0001, dx, dy)
        if self.system == "mac":
            return self.run(["cliclick", f"m:{dx:+d},{dy:+d}"])
        self.run(["xdotool", "mousemove_relative", "--", str(dx), str(dy)])

    def click(self, button):
        if self.system == "windows":
            down, up = (0x0002, 0x0004) if button == "left" else (0x0008, 0x0010)
            self._win_mouse(down)
            return self._win_mouse(up)
        if self.system == "mac":
            return self.run(["cliclick", "c:." if button == "left" else "rc:."])
        self.run(["xdotool", "click", "1" if button == "left" else "3"])

    def click_at(self, x, y):
        """x and y are 0 to 1000 across the screen, so the phone needs no pixel sizes."""
        if self.dry_run:
            return
        w, h = self.size()
        px, py = x * (w - 1) // 1000, y * (h - 1) // 1000
        if self.system == "windows":
            import ctypes
            ctypes.windll.user32.SetCursorPos(px, py)
            self._win_mouse(0x0002)
            return self._win_mouse(0x0004)
        if self.system == "mac":
            return self.run(["cliclick", f"c:{px},{py}"])
        self.run(["xdotool", "mousemove", str(px), str(py), "click", "1"])

    def scroll(self, amount):
        if self.system == "windows":
            return self._win_mouse(0x0800, 0, 0, amount * 120)
        if self.system == "mac":
            raise ValueError("Scrolling is not supported on macOS yet.")
        for _ in range(abs(amount)):
            self.run(["xdotool", "click", "4" if amount < 0 else "5"])

    def key(self, name):
        if self.system == "windows":
            if not self.dry_run:
                import ctypes
                ctypes.windll.user32.keybd_event(WIN_KEYS[name], 0, 0, 0)
                ctypes.windll.user32.keybd_event(WIN_KEYS[name], 0, 2, 0)
        elif self.system == "mac":
            self.run(["cliclick", "kp:" + MAC_KEYS[name]])
        else:
            self.run(["xdotool", "key", X_KEYS[name]])

    def text(self, text):
        if self.system == "windows":
            return self._win_text(text)
        if self.system == "mac":
            return self.run(["cliclick", "t:" + text])
        self.run(["xdotool", "type", "--delay", "20", "--", text])

    # ----- Windows internals
    def _win_mouse(self, flags, dx=0, dy=0, data=0):
        if not self.dry_run:
            import ctypes
            ctypes.windll.user32.mouse_event(flags, dx, dy, data, 0)

    def _win_text(self, text):
        if self.dry_run:
            return
        import ctypes
        from ctypes import wintypes

        class Mouse(ctypes.Structure):
            _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("data", wintypes.DWORD),
                        ("flags", wintypes.DWORD), ("time", wintypes.DWORD), ("extra", ctypes.c_size_t)]

        class Keyboard(ctypes.Structure):
            _fields_ = [("vk", wintypes.WORD), ("scan", wintypes.WORD), ("flags", wintypes.DWORD),
                        ("time", wintypes.DWORD), ("extra", ctypes.c_size_t)]

        class Input(ctypes.Structure):
            class _Union(ctypes.Union):
                _fields_ = [("mouse", Mouse), ("keyboard", Keyboard)]
            _anonymous_ = ("u",)
            _fields_ = [("type", wintypes.DWORD), ("u", _Union)]

        units = struct.unpack(f"<{len(text.encode('utf-16-le')) // 2}H", text.encode("utf-16-le"))
        events = []
        for unit in units:
            for flags in (0x0004, 0x0004 | 0x0002):
                events.append(Input(1, Input._Union(keyboard=Keyboard(0, unit, flags, 0, 0))))
        array = (Input * len(events))(*events)
        ctypes.windll.user32.SendInput(len(events), array, ctypes.sizeof(Input))
