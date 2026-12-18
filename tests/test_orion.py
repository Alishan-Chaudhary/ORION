import array
import json
import math
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

from orion.commands import parse_english, validate
from orion.devices import Devices, check_input
from orion.server import Hub, make_handler
from orion.voice import VoiceBook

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


class Languages(unittest.TestCase):
    def test_other_languages(self):
        cases = {"batti balau": ("device_power", "light"), "बत्ती बाल": ("device_power", "light"),
                 "enciende la luz": ("device_power", "luz"), "mom lai phone gara": ("call", "mom"),
                 "appelle mom": ("call", "mom"), "tv band karo": ("device_power", "tv"),
                 "ac 24 ma set gara": ("set_temperature", None)}
        for text, (action, name) in cases.items():
            intent = parse_english(text)
            self.assertIsNotNone(intent, text)
            self.assertEqual(intent["action"], action, text)

    def test_unknown_language_is_ignored(self):
        self.assertIsNone(parse_english("zxqv blorp"))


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

    def test_routine_runs_steps_and_still_asks_before_locking(self):
        result = self.hub.command("Good night")
        self.assertIn("Turned off the light.", result["reply"])
        self.assertIn("confirm", result)
        self.assertEqual(self.hub.confirm(result["confirm"])["reply"], "Laptop locked.")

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


def tone(*pitches, seconds=0.3, stretch=1.0):
    """Made-up "words" from tones. They test the maths, not real speech."""
    samples = array.array("h")
    for pitch in pitches:
        for i in range(int(16000 * seconds * stretch)):
            t = i / 16000
            samples.append(int(6000 * (math.sin(2 * math.pi * pitch * t)
                                       + 0.5 * math.sin(2 * math.pi * pitch * 2.7 * t))))
    return samples.tobytes()


class RemoteInput(unittest.TestCase):
    def test_only_small_known_events(self):
        good = [{"kind": "move", "dx": 5, "dy": -5}, {"kind": "click", "button": "left"},
                {"kind": "key", "key": "enter"}, {"kind": "text", "text": "hello"},
                {"kind": "scroll", "amount": 3}]
        for event in good:
            self.assertEqual(check_input(event), event)
        bad = [{"kind": "move", "dx": 9999, "dy": 0}, {"kind": "key", "key": "f4"},
               {"kind": "key", "key": "win+r"}, {"kind": "text", "text": "a" * 101},
               {"kind": "text", "text": "line\nbreak"}, {"kind": "move", "dx": True, "dy": 0},
               {"kind": "click", "button": "left", "extra": 1}, {"kind": "shell"}, "move", None]
        for event in bad:
            self.assertIsNone(check_input(event), event)

    def test_off_by_default(self):
        hub = Hub(TOKEN, Devices(CONFIG, dry_run=True))
        self.assertIn("off", hub.remote({"kind": "click", "button": "left"})["reply"])
        hub.allow_input = True
        self.assertEqual(hub.remote({"kind": "click", "button": "left"})["reply"], "ok")


class Voice(unittest.TestCase):
    now = 0

    def test_teach_then_recognise(self):
        with tempfile.TemporaryDirectory() as folder:
            book = VoiceBook(Path(folder) / "voice.json")
            book.teach("turn on the light", tone(300, 900, 500))
            book.teach("call mom", tone(1500, 400, 2200))
            saved = VoiceBook(Path(folder) / "voice.json")
            self.assertEqual(saved.recognise(tone(300, 900, 500, stretch=1.2)), "turn on the light")
            self.assertEqual(saved.recognise(tone(1500, 400, 2200, stretch=0.85)), "call mom")
            hub = Hub(TOKEN, Devices(CONFIG, dry_run=True), saved)
            self.assertIn("confirm", hub.listen(tone(1500, 400, 2200)))
            self.assertIn("silence", hub.listen(bytes(32000))["reply"])

    def test_wake_word_then_command(self):
        with tempfile.TemporaryDirectory() as folder:
            book = VoiceBook(Path(folder) / "voice.json")
            hub = Hub(TOKEN, Devices(CONFIG, dry_run=True), book, clock=lambda: self.now)
            self.now = 0
            self.assertIn("Saved", hub.teach("hey orion", tone(700, 1800, 400))["reply"])
            hub.teach("turn on the light", tone(300, 900, 500))
            self.assertEqual(hub.hear(tone(300, 900, 500))["reply"], "")   # no wake word: ignored
            self.assertEqual(hub.hear(tone(700, 1800, 400))["reply"], "Yes?")
            self.assertEqual(hub.hear(tone(300, 900, 500))["reply"], "Turned on the light.")
            self.assertEqual(hub.hear(tone(300, 900, 500))["reply"], "")   # disarmed again
            hub.hear(tone(700, 1800, 400))
            self.now = 9                                                   # armed window ran out
            self.assertEqual(hub.hear(tone(300, 900, 500))["reply"], "")


if __name__ == "__main__":
    unittest.main()
