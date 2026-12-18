"""Browser automation from scratch: Chrome DevTools Protocol over a tiny WebSocket client.

Orion starts its own Chrome or Edge window with its own profile folder, so it never touches
your normal browser. Sign in to sites once in that window; the profile keeps you signed in.
"""
import base64
import json
import os
import shutil
import socket
import struct
import subprocess
import time
import urllib.parse
import urllib.request

NAMES = ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome",
         "microsoft-edge", "msedge")
PLACES = (r"C:\Program Files\Google\Chrome\Application\chrome.exe",
          r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
          r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
          "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
          "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge")


def find_browser(configured=None):
    for path in (os.environ.get("ORION_BROWSER"), configured):
        if path and os.path.exists(path):
            return path
    for name in NAMES:
        found = shutil.which(name)
        if found:
            return found
    for path in PLACES:
        if os.path.exists(path):
            return path
    raise ValueError("I can't find Chrome or Edge. Set browser_path in config.json.")


def check_url(url):
    """Only plain web pages. No file:, javascript:, data: or other schemes."""
    url = url.strip()
    if "://" not in url:
        url = "https://" + url
    parts = urllib.parse.urlsplit(url)
    try:
        parts.port
    except ValueError:
        raise ValueError("I only open normal web addresses.") from None
    host = parts.hostname or ""
    if parts.scheme not in ("http", "https") or " " in url or not ("." in host or host == "localhost"):
        raise ValueError("I only open normal web addresses.")
    return url


class WebSocket:
    def __init__(self, host, port, path):
        self.sock = socket.create_connection((host, port), timeout=15)
        key = base64.b64encode(os.urandom(16)).decode()
        self.sock.sendall((f"GET {path} HTTP/1.1\r\nHost: {host}:{port}\r\nUpgrade: websocket\r\n"
                           f"Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\n"
                           "Sec-WebSocket-Version: 13\r\n\r\n").encode())
        head = b""
        while b"\r\n\r\n" not in head:
            more = self.sock.recv(1)
            if not more:
                raise ValueError("The browser refused the connection.")
            head += more
        if b" 101 " not in head.split(b"\r\n")[0]:
            raise ValueError("The browser refused the connection.")

    def _read(self, n):
        data = b""
        while len(data) < n:
            more = self.sock.recv(n - len(data))
            if not more:
                raise ConnectionError("The browser closed.")
            data += more
        return data

    def _frame(self, opcode, payload):
        n = len(payload)
        head = bytearray([0x80 | opcode])
        if n < 126:
            head.append(0x80 | n)
        elif n < 65536:
            head += bytes([0x80 | 126]) + struct.pack(">H", n)
        else:
            head += bytes([0x80 | 127]) + struct.pack(">Q", n)
        mask = os.urandom(4)
        self.sock.sendall(bytes(head) + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(payload)))

    def send(self, text):
        self._frame(1, text.encode())

    def recv(self):
        message = b""
        while True:
            first, second = self._read(2)
            n = second & 0x7F
            if n == 126:
                n = struct.unpack(">H", self._read(2))[0]
            elif n == 127:
                n = struct.unpack(">Q", self._read(8))[0]
            payload = self._read(n)
            opcode = first & 0x0F
            if opcode == 8:
                raise ConnectionError("The browser closed.")
            if opcode == 9:
                self._frame(10, payload)
                continue
            message += payload
            if first & 0x80:
                return message.decode()

    def close(self):
        try:
            self.sock.close()
        except OSError:
            pass


FIND_FIELD = """(()=>{let e=document.activeElement;
const ok=x=>x&&(x.isContentEditable||(/^(INPUT|TEXTAREA)$/.test(x.tagName)&&
!/^(checkbox|radio|button|submit|file|password|image|reset)$/.test(x.type)));
if(!ok(e)){e=[...document.querySelectorAll('input,textarea,[contenteditable=true]')]
.find(x=>ok(x)&&x.getBoundingClientRect().width>0);if(e)e.focus();}
return !!e&&ok(e);})()"""


class Browser:
    def __init__(self, path=None, profile="browser-profile", args=(), headless=False):
        self.path, self.profile, self.args, self.headless = path, profile, list(args), headless
        self.process = self.ws = self.port = None
        self.next_id = 0

    # ----- connection
    def _alive(self):
        return self.process and self.process.poll() is None and self.ws

    def _ensure(self):
        if self._alive():
            return
        if self.ws:
            self.ws.close()
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            self.port = probe.getsockname()[1]
        argv = [find_browser(self.path), f"--remote-debugging-port={self.port}",
                "--remote-debugging-address=127.0.0.1", f"--user-data-dir={os.path.abspath(self.profile)}",
                "--no-first-run", "--no-default-browser-check"] + self.args
        if self.headless:
            argv.append("--headless=new")
        self.process = subprocess.Popen(argv + ["about:blank"], stdout=subprocess.DEVNULL,
                                        stderr=subprocess.DEVNULL)
        base = f"http://127.0.0.1:{self.port}"
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        for _ in range(60):
            try:
                pages = [t for t in json.load(opener.open(base + "/json/list", timeout=2))
                         if t.get("type") == "page" and t.get("webSocketDebuggerUrl")]
                if pages:
                    path = urllib.parse.urlsplit(pages[0]["webSocketDebuggerUrl"]).path
                    self.ws = WebSocket("127.0.0.1", self.port, path)
                    break
            except OSError:
                pass
            time.sleep(0.25)
        else:
            raise ValueError("The browser did not start.")
        self.call("Page.enable")

    def call(self, method, params=None, wait_for=None, timeout=15):
        self.next_id += 1
        mine = self.next_id
        self.ws.send(json.dumps({"id": mine, "method": method, "params": params or {}}))
        deadline, answer, seen = time.monotonic() + timeout, None, wait_for is None
        self.ws.sock.settimeout(timeout)
        while answer is None or not seen:
            if time.monotonic() > deadline:
                break
            try:
                message = json.loads(self.ws.recv())
            except socket.timeout:
                break
            if message.get("id") == mine:
                if "error" in message:
                    raise ValueError("The browser could not do that.")
                answer = message.get("result", {})
            elif message.get("method") == wait_for:
                seen = True
        return answer or {}

    def _eval(self, js):
        result = self.call("Runtime.evaluate", {"expression": js, "returnByValue": True})
        return result.get("result", {}).get("value")

    # ----- things you can ask for
    def open(self, url):
        self._ensure()
        self.call("Page.navigate", {"url": check_url(url)}, wait_for="Page.loadEventFired", timeout=15)

    def click(self, text):
        self._ensure()
        js = ("(()=>{const t=%s;const vis=e=>{const r=e.getBoundingClientRect();"
              "return r.width>0&&r.height>0&&getComputedStyle(e).visibility!=='hidden'};"
              "const label=e=>((e.innerText||e.value||e.getAttribute('aria-label')||e.title||"
              "e.placeholder||'')+'').trim().toLowerCase();"
              "const els=[...document.querySelectorAll('a,button,input,textarea,select,"
              "[role=button],[role=link],[onclick],label')].filter(vis);"
              "const m=els.find(e=>label(e)===t)||els.find(e=>label(e).includes(t));"
              "if(!m)return null;m.scrollIntoView({block:'center'});m.click();"
              "if(m.focus)m.focus();return label(m).slice(0,60)||'ok'})()") % json.dumps(text.lower())
        if self._eval(js) is None:
            raise ValueError(f"I can't see a button or link called '{text}'.")

    def type(self, text):
        self._ensure()
        if not self._eval(FIND_FIELD):
            raise ValueError("I can't find a text box to type in. (I never type into password boxes.)")
        self.call("Input.insertText", {"text": text})

    def press_enter(self):
        self._ensure()
        for kind in ("keyDown", "keyUp"):
            self.call("Input.dispatchKeyEvent", {"type": kind, "key": "Enter", "code": "Enter",
                                                 "windowsVirtualKeyCode": 13, "text": "\r"})

    def scroll(self, direction):
        self._ensure()
        self._eval("window.scrollBy(0, %s * window.innerHeight * 0.8)" % (-1 if direction == "up" else 1))

    def back(self):
        self._ensure()
        self._eval("history.back()")

    def read(self):
        self._ensure()
        page = self._eval("({title: document.title, text: document.body ? document.body.innerText : ''})")
        text = " ".join(((page or {}).get("text") or "").split())[:300]
        return f"{(page or {}).get('title', '')}. {text}".strip(". ") or "The page is empty."

    def close(self):
        if self.ws:
            self.ws.close()
        if self.process and self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.process.kill()
