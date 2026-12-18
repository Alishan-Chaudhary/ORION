"""The hub. Runs on the laptop; phone and laptop browsers talk to it."""
import argparse
import base64
import hmac
import json
import logging
import os
import secrets
import ssl
import urllib.parse
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .commands import needs_confirmation, parse_english
from .devices import Devices, check_input
from .voice import VoiceBook

WEB = Path(__file__).resolve().parent.parent / "web" / "index.html"
log = logging.getLogger("orion")
WAKE = "hey orion"   # teach this phrase by voice, like any other
ARMED_SECONDS = 8


class Hub:
    def __init__(self, token, devices, voice=None, clock=time.monotonic, allow_input=False,
                 allow_screen=False):
        if len(token) < 24:
            raise ValueError("The access token must be at least 24 characters.")
        self.token, self.devices, self.voice = token, devices, voice
        self.voice_lock = threading.Lock()
        self.allow_input, self.allow_screen, self.armed_until = allow_input, allow_screen, 0
        self.stopper = None   # set by main(); called when you say "stop orion"
        self.clock, self.lock = clock, threading.Lock()
        self.pending, self.failures = {}, {}

    def authorised(self, client, header):
        """Constant-time token check; 5 bad tries locks that address out for 60s."""
        with self.lock:
            recent = [t for t in self.failures.get(client, []) if self.clock() - t < 60]
            self.failures[client] = recent
            if len(recent) >= 5:
                return False
            ok = hmac.compare_digest((header or "").encode(), f"Bearer {self.token}".encode())
            if not ok:
                recent.append(self.clock())
            return ok

    def routine_exists(self, text):
        return " ".join(text.lower().split()) in self.devices.config.get("routines", {})

    def teach(self, command, pcm):
        command = command.strip().lower()
        if command != WAKE and not parse_english(command) and not self.routine_exists(command):
            return {"reply": "Type a command I know first, for example: turn on the light"}
        try:
            with self.voice_lock:
                count = self.voice.teach(command, pcm)
        except ValueError as error:
            return {"reply": str(error)}
        return {"reply": f"Saved recording {count} for: {command}"}

    def hear(self, pcm):
        """Always-listening mode: ignore everything until the taught wake phrase."""
        try:
            with self.voice_lock:
                command = self.voice.recognise(pcm)
        except ValueError:
            return {"reply": ""}
        armed = self.clock() < self.armed_until
        if not armed:
            if command == WAKE:
                self.armed_until = self.clock() + ARMED_SECONDS
                return {"reply": "Yes?"}
            return {"reply": ""}
        self.armed_until = 0
        if not command or command == WAKE:
            return {"reply": "I'm not sure what you said."}
        result = self.command(command)
        result["heard"] = command
        return result

    def screen_png(self, width):
        if not self.allow_screen:
            raise PermissionError
        return self.devices.laptop.screenshot(width)

    def remote(self, event):
        if not self.allow_input:
            return {"reply": "Remote mouse and keyboard are off. Start Orion with --allow-input."}
        event = check_input(event)
        if not event:
            return {"reply": "Bad input."}
        try:
            self.devices.remote_input(event)
        except ValueError as error:
            return {"reply": str(error)}
        return {"reply": "ok"}

    def listen(self, pcm):
        try:
            with self.voice_lock:
                command = self.voice.recognise(pcm)
        except ValueError as error:
            return {"reply": str(error)}
        if not command:
            return {"reply": "I'm not sure what you said. Try again, or teach me that phrase."}
        result = self.command(command)
        result["heard"] = command
        return result

    def routine(self, text):
        """A named list of commands from config.json, e.g. "good night"."""
        steps = self.devices.config.get("routines", {}).get(" ".join(text.lower().split()))
        if not steps:
            return None
        replies, confirm = [], None
        for step in steps:
            intent = parse_english(step)
            if not intent:
                replies.append(f"Skipped '{step}' (not understood).")
            elif needs_confirmation(intent):
                confirm = confirm or self.command(step)
            else:
                replies.append(self.execute(intent)["reply"])
        result = {"reply": " ".join(replies) or "Done."}
        if confirm:
            result["reply"] += " " + confirm["reply"]
            result["confirm"] = confirm["confirm"]
        return result

    def command(self, text):
        routine = self.routine(text)
        if routine:
            return routine
        intent = parse_english(text)
        if not intent:
            return {"reply": "Sorry, I didn't understand that."}
        if needs_confirmation(intent):
            key = secrets.token_urlsafe(16)
            with self.lock:
                self.pending[key] = (intent, self.clock() + 60)
            detail = " ".join(str(v) for v in intent["args"].values())
            return {"reply": f"Confirm: {intent['action'].replace('_', ' ')} {detail}".strip() + "?",
                    "confirm": key}
        return self.execute(intent)

    def confirm(self, key):
        with self.lock:
            intent, expires = self.pending.pop(key, (None, 0))
        if not intent or self.clock() > expires:
            return {"reply": "That request expired. Please say it again."}
        return self.execute(intent)

    def execute(self, intent):
        log.info("run %s", intent["action"])
        if intent["action"] == "orion_stop":
            if self.stopper:
                threading.Timer(0.5, self.stopper).start()
            return {"reply": "Stopping Orion. It starts again at your next login."}
        try:
            return {"reply": self.devices.run(intent)}
        except ValueError as error:
            return {"reply": str(error)}
        except Exception:
            log.exception("action failed")
            return {"reply": "That didn't work. Check the Orion log on the laptop."}


def _read(name):
    path = Path(name)
    return path.read_text().strip() if path.exists() else ""


def load_token(from_env=None):
    """Same token every start: environment variable, else orion-token.txt (made once, owner-only)."""
    if from_env:
        return from_env
    path = Path("orion-token.txt")
    if path.exists():
        return path.read_text().strip()
    token = secrets.token_urlsafe(32)
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w") as f:
        f.write(token + "\n")
    return token


def make_handler(hub):
    class Handler(BaseHTTPRequestHandler):
        timeout = 15

        def _send(self, status, body, kind="application/json"):
            self.send_response(status)
            self.send_header("Content-Type", kind if kind.startswith("image/") else kind + "; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Content-Security-Policy",
                             "default-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
                             "img-src 'self' blob:")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, status, data):
            self._send(status, json.dumps(data).encode())

        def do_GET(self):
            if self.path == "/":
                self._send(200, WEB.read_bytes(), "text/html")
            elif self.path.split("?")[0] == "/api/screen":
                if not hub.authorised(self.client_address[0], self.headers.get("Authorization")):
                    return self._json(401, {"reply": "Wrong access token."})
                query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
                try:
                    width = min(1600, max(200, int(query.get("w", ["800"])[0])))
                    self._send(200, hub.screen_png(width), "image/png")
                except PermissionError:
                    self._json(403, {"reply": "Screen sharing is off. Start Orion with --allow-screen."})
                except (ValueError, OSError) as error:
                    self._json(500, {"reply": str(error)})
            else:
                self._json(404, {"reply": "Not found"})

        def do_POST(self):
            if not hub.authorised(self.client_address[0], self.headers.get("Authorization")):
                return self._json(401, {"reply": "Wrong access token."})
            fields = {"/api/command": ["text"], "/api/confirm": ["confirm"],
                      "/api/teach": ["command", "audio"], "/api/listen": ["audio"],
                      "/api/hear": ["audio"], "/api/input": ["event"]}.get(self.path)
            if not fields:
                return self._json(404, {"reply": "Not found"})
            try:
                length = int(self.headers.get("Content-Length", 0))
                if not 0 < length <= (200_000 if "audio" in fields else 2000):
                    raise ValueError
                body = json.loads(self.rfile.read(length))
                values = [body[name] for name in fields]
                if fields == ["event"]:
                    values = [values[0]]
                elif not all(isinstance(v, str) and v.strip() for v in values):
                    raise ValueError
                if "audio" in fields:
                    values[-1] = base64.b64decode(values[-1], validate=True)
            except (ValueError, KeyError, TypeError):
                return self._json(400, {"reply": "Bad request."})
            run = {"/api/command": hub.command, "/api/confirm": hub.confirm,
                   "/api/teach": hub.teach, "/api/listen": hub.listen,
                   "/api/hear": hub.hear, "/api/input": hub.remote}[self.path]
            try:
                result = run(*values)
            except Exception:
                log.exception("request failed")
                result = {"reply": "Something went wrong. Check the Orion log."}
            self._json(200, result)

        def log_message(self, *args):
            pass

    return Handler


def main():
    parser = argparse.ArgumentParser(description="Orion hub")
    parser.add_argument("--config", default="config.json")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--cert")
    parser.add_argument("--key")
    parser.add_argument("--allow-input", action="store_true", help="let the phone move the laptop mouse and type")
    parser.add_argument("--allow-screen", action="store_true", help="let the phone see the laptop screen")
    parser.add_argument("--dry-run", action="store_true", help="reply without touching devices")
    args = parser.parse_args()
    if args.host != "127.0.0.1" and not args.cert:
        parser.error("Listening on the network needs --cert and --key, so the token is encrypted.")
    logging.basicConfig(filename="orion.log", level=logging.INFO, format="%(asctime)s %(message)s")
    config = json.loads(Path(args.config).read_text(encoding="utf-8"))
    token = load_token(os.environ.get("ORION_TOKEN"))
    hub = Hub(token, Devices(config, os.environ.get("ORION_HA_TOKEN") or _read("ha-token.txt"), args.dry_run),
              VoiceBook("voice.json"), allow_input=args.allow_input,
              allow_screen=args.allow_screen)
    server = ThreadingHTTPServer((args.host, args.port), make_handler(hub))
    hub.stopper = lambda: threading.Thread(target=server.shutdown).start()
    if args.cert:
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(args.cert, args.key)
        server.socket = context.wrap_socket(server.socket, server_side=True)
    print(f"Orion: {'https' if args.cert else 'http'}://{args.host}:{args.port}")
    print(f"Access token (keep it private): {token}")
    server.serve_forever()


if __name__ == "__main__":
    main()
