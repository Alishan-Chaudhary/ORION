import json
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

from orion.commands import parse_english, validate
from orion.devices import Devices
from orion.server import Hub, make_handler

CONFIG = json.loads((Path(__file__).parent.parent / "config.example.json").read_text())
TOKEN = "t" * 32


class Parsing(unittest.TestCase):
    def test_commands(self):
        cases = {"Orion, call Mom": "call", "Orion use mobile": "phone_mirror",
                 "open youtube on my phone": "phone_open", "open notepad": "laptop_open",
                 "turn on the light": "device_power", "switch the tv off": "device_power",
                 "set AC to 24": "set_temperature", "lock my laptop": "laptop_lock"}
        for text, action in cases.items():
            self.assertEqual(parse_english(text)["action"], action, text)

    def test_rejects_anything_not_allowed(self):
        for bad in [{"action": "shell", "args": {"cmd": "del"}}, {"action": [], "args": {}},
                    {"action": "set_temperature", "args": {"celsius": 99}},
                    {"action": "call", "args": {"contact": "mom", "extra": 1}}, "call", None]:
            self.assertIsNone(validate(bad), bad)


class HubRules(unittest.TestCase):
    def setUp(self):
        self.now = 0
        self.hub = Hub(TOKEN, Devices(CONFIG, dry_run=True), clock=lambda: self.now)

    def test_call_needs_single_use_confirmation(self):
        key = self.hub.command("call mom")["confirm"]
        self.assertEqual(self.hub.confirm(key)["reply"], "Calling mom.")
        self.assertIn("expired", self.hub.confirm(key)["reply"])

    def test_confirmation_expires(self):
        key = self.hub.command("call mom")["confirm"]
        self.now = 61
        self.assertIn("expired", self.hub.confirm(key)["reply"])

    def test_unknown_names_do_nothing(self):
        self.assertIn("I don't have", self.hub.command("open cmd; del *")["reply"])

    def test_lockout(self):
        for _ in range(5):
            self.assertFalse(self.hub.authorised("x", "Bearer wrong"))
        self.assertFalse(self.hub.authorised("x", "Bearer " + TOKEN))
        self.now = 61
        self.assertTrue(self.hub.authorised("x", "Bearer " + TOKEN))


class Http(unittest.TestCase):
    def test_token_is_required(self):
        hub = Hub(TOKEN, Devices(CONFIG, dry_run=True))
        server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(hub))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{server.server_port}/api/command"
        body = json.dumps({"text": "turn on the light"}).encode()
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            with self.assertRaises(urllib.error.HTTPError) as caught:
                opener.open(urllib.request.Request(url, body))
            self.assertEqual(caught.exception.code, 401)
            good = urllib.request.Request(url, body, {"Authorization": "Bearer " + TOKEN})
            self.assertEqual(json.load(opener.open(good))["reply"], "Turned on the light.")
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    unittest.main()
