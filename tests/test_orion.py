import array
import os
import re
import struct
import zlib
import json
import math
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from orion.commands import parse_english, validate
from orion.browser import Browser, check_url, find_browser
from orion.commands import needs_confirmation
from orion.devices import Devices, check_input
from orion.laptop import Laptop, png_from_bgra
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


class StopAndAutostart(unittest.TestCase):
    def test_stop_orion(self):
        stopped = []
        hub = Hub(TOKEN, Devices(CONFIG, dry_run=True))
        hub.stopper = lambda: stopped.append(1)
        for phrase in ("stop orion", "Orion, quit", "shut down orion"):
            self.assertIn("Stopping", hub.command(phrase)["reply"], phrase)
        import time
        time.sleep(0.8)
        self.assertEqual(len(stopped), 3)

    def test_token_is_stable_and_private(self):
        from orion.server import load_token
        with tempfile.TemporaryDirectory() as folder:
            old = os.getcwd(); os.chdir(folder)
            try:
                first = load_token()
                self.assertEqual(load_token(), first)
                self.assertGreaterEqual(len(first), 24)
                self.assertEqual(os.stat("orion-token.txt").st_mode & 0o077, 0)
                self.assertEqual(load_token("override" * 4), "override" * 4)
            finally:
                os.chdir(old)

    def test_autostart_files(self):
        from orion.install import plan
        path, text, _ = plan("windows", r"C:\Python\python.exe", "C:/orion", ["--allow-input"], "C:/Users/me")
        self.assertTrue(str(path).endswith("Startup/Orion.bat"))
        self.assertIn("pythonw.exe -m orion.server --allow-input", text)
        path, text, start = plan("mac", "/usr/bin/python3", "/o", [], "/Users/me")
        self.assertIn("RunAtLoad", text); self.assertIn("com.orion.assistant", str(path))
        path, text, start = plan("linux", "/usr/bin/python3", "/home/me/my orion", [], "/home/me")
        self.assertIn("WorkingDirectory=/home/me/my orion", text)
        self.assertIn("ExecStart=/usr/bin/python3 -m orion.server", text)
        self.assertIn(["systemctl", "--user", "enable", "--now", "orion"], start)


class SetupWizard(unittest.TestCase):
    def test_scripted_setup_makes_a_working_config(self):
        from orion.wizard import Wizard
        answers = iter(["android", "Mom", "+9779800000000", "bad name!", "", "y",   # phone, contacts, apps
                        "2", "light", "http://10.0.0.5/on", "http://10.0.0.5/off", ""])  # room devices
        said = []
        with tempfile.TemporaryDirectory() as folder:
            wizard = Wizard(ask=lambda prompt: next(answers), say=said.append, system="linux", folder=folder)
            config = wizard.build_config()
        self.assertEqual(config["contacts"], {"mom": "+9779800000000"})
        self.assertEqual(config["http_devices"]["light"]["off"], "http://10.0.0.5/off")
        self.assertIn("youtube", config["phone_apps"])
        hub = Hub(TOKEN, Devices(config, dry_run=True))
        self.assertEqual(hub.command("turn on the light")["reply"], "Turned on the light.")
        self.assertIn("confirm", hub.command("call mom"))

    def test_both_phones_and_bad_answer(self):
        from orion.wizard import Wizard
        said = []
        answers = iter(["banana", "both", "", "n", "3"])
        with tempfile.TemporaryDirectory() as folder:
            config = Wizard(ask=lambda p: next(answers), say=said.append, system="windows", folder=folder).build_config()
        self.assertEqual(config["phone_type"], "android")
        self.assertTrue(any("type android, iphone or both" in m for m in said))
        self.assertTrue(any("cannot control an iPhone" in m for m in said))

    def test_bad_numbers_and_addresses_are_skipped(self):
        from orion.wizard import Wizard
        answers = iter(["iphone", "dad", "12", "", "2", "fan", "file:///x", "http://a/off", ""])
        with tempfile.TemporaryDirectory() as folder:
            config = Wizard(ask=lambda p: next(answers), say=lambda m: None, system="mac", folder=folder).build_config()
        self.assertEqual(config["contacts"], {})
        self.assertEqual(config["phone_type"], "ios")
        self.assertEqual(config["http_devices"], {})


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


class Extras(unittest.TestCase):
    def test_more_languages(self):
        cases = {"schalte das licht ein": "light", "spegni la luce": "light", "включи свет": "light",
                 "ışığı kapat": "light", "关灯": "light", "電気をつけて": "light", "불 꺼줘": "light",
                 "شغل الضوء": "light", "bật đèn": "light", "เปิดไฟ": "light", "enciende la luz": "light",
                 "éteins la lumière": "light", "बत्ती चालू करो": "light"}
        for text, device in cases.items():
            intent = parse_english(text)
            self.assertIsNotNone(intent, text)
            self.assertEqual((intent["action"], intent["args"]["device"]), ("device_power", device), text)
        self.assertEqual(parse_english("ruf mom an")["args"], {"contact": "mom"})

    def test_png_is_valid(self):
        data = png_from_bgra(3, 2, bytes(range(24)))
        self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")
        pos, chunks = 8, {}
        while pos < len(data):
            n, tag = struct.unpack(">I4s", data[pos:pos + 8])
            body = data[pos + 8:pos + 8 + n]
            self.assertEqual(struct.unpack(">I", data[pos + 8 + n:pos + 12 + n])[0], zlib.crc32(tag + body))
            chunks[tag] = body
            pos += 12 + n
        self.assertEqual(struct.unpack(">II", chunks[b"IHDR"][:8]), (3, 2))
        self.assertEqual(len(zlib.decompress(chunks[b"IDAT"])), 2 * (1 + 3 * 3))

    def test_laptop_commands_per_system(self):
        for system, expect in {"linux": [["xdotool", "key", "Return"], ["xdotool", "type", "--delay", "20", "--", "hi"],
                                          ["loginctl", "lock-session"]],
                               "mac": [["cliclick", "kp:return"], ["cliclick", "t:hi"], ["pmset", "displaysleepnow"]]}.items():
            seen = []
            laptop = Laptop(system, run=lambda argv, wait=True: seen.append(argv) or b"")
            laptop.key("enter"); laptop.text("hi"); laptop.lock()
            self.assertEqual(seen, expect, system)

    def test_missing_tool_is_a_clear_error(self):
        with self.assertRaises(ValueError) as caught:
            Laptop("linux").key("enter") if False else Laptop._real_run(["definitely-not-installed-xyz"])
        self.assertIn("not installed", str(caught.exception))

    def test_input_validation_click_at(self):
        self.assertIsNotNone(check_input({"kind": "click_at", "x": 0, "y": 1000}))
        self.assertIsNone(check_input({"kind": "click_at", "x": 1001, "y": 0}))

    def test_iphone_rules(self):
        seen = []
        config = dict(CONFIG, phone_type="ios")
        mac = Devices(config, laptop=Laptop("mac", run=lambda argv, wait=True: seen.append(argv) or b""))
        self.assertIn("iPhone", mac.do_call("mom"))
        self.assertEqual(seen, [["open", "tel:+9779800000000"]])
        windows = Devices(config, dry_run=True, laptop=Laptop("windows", dry_run=True))
        for action in (lambda: windows.do_call("mom"), lambda: windows.do_phone_open("youtube"),
                       lambda: windows.do_phone_mirror()):
            with self.assertRaises(ValueError):
                action()

    def test_http_devices(self):
        seen = []
        config = dict(CONFIG, http_devices={"fan": {"on": "http://10.0.0.5/on"},
                                            "ac": {"temperature": "http://10.0.0.6/t?c={celsius}"}})
        devices = Devices(config)
        devices._get = seen.append
        devices.do_device_power("fan", "on")
        devices.do_set_temperature(22)
        self.assertEqual(seen, ["http://10.0.0.5/on", "http://10.0.0.6/t?c=22"])
        with self.assertRaises(ValueError):
            Devices(dict(CONFIG, http_devices={"x": {"on": "file:///etc/passwd"}}), ).do_device_power("x", "on")

    def test_browser_commands_and_confirmation(self):
        self.assertEqual(parse_english("go to example.com")["action"], "browser_open")
        self.assertEqual(parse_english("click the login button")["args"], {"text": "login"})
        self.assertEqual(parse_english("search for cats in the browser")["action"], "browser_search")
        self.assertTrue(needs_confirmation(parse_english("press enter")))
        self.assertTrue(needs_confirmation(parse_english("click buy now")))
        self.assertFalse(needs_confirmation(parse_english("click next")))
        self.assertFalse(needs_confirmation(parse_english("scroll down")))

    def test_only_web_addresses(self):
        for bad in ["javascript:alert(1)", "file:///etc/passwd", "data:text/html,x", "ftp://a.com", "http://"]:
            with self.assertRaises(ValueError, msg=bad):
                check_url(bad)

    def test_screen_needs_permission_and_token(self):
        for allow in (False, True):
            hub = Hub(TOKEN, Devices(CONFIG, dry_run=True), allow_screen=allow)
            server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(hub))
            threading.Thread(target=server.serve_forever, daemon=True).start()
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            url = f"http://127.0.0.1:{server.server_port}/api/screen"
            try:
                with self.assertRaises(urllib.error.HTTPError) as caught:
                    opener.open(url)
                self.assertEqual(caught.exception.code, 401)
                request = urllib.request.Request(url, headers={"Authorization": "Bearer " + TOKEN})
                if allow:
                    self.assertEqual(opener.open(request).read()[:4], b"\x89PNG")
                else:
                    with self.assertRaises(urllib.error.HTTPError) as caught:
                        opener.open(request)
                    self.assertEqual(caught.exception.code, 403)
            finally:
                server.shutdown(); server.server_close()


@unittest.skipUnless(os.environ.get("ORION_BROWSER"), "set ORION_BROWSER to a Chrome/Chromium to run")
class RealBrowser(unittest.TestCase):
    def test_drive_a_page(self):
        page = (b"<title>Shop</title><input id=q placeholder='Search'><input type=password placeholder='Pass'>"
                b"<button onclick=\"document.title='Clicked '+document.getElementById('q').value\">Go now</button>")
        class Page(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200); self.send_header("Content-Type", "text/html")
                self.send_header("Content-Length", str(len(page))); self.end_headers(); self.wfile.write(page)
            def log_message(self, *a): pass
        site = ThreadingHTTPServer(("127.0.0.1", 0), Page)
        threading.Thread(target=site.serve_forever, daemon=True).start()
        with tempfile.TemporaryDirectory() as profile:
            browser = Browser(os.environ["ORION_BROWSER"], profile, ["--no-sandbox"], headless=True)
            try:
                browser.open(f"http://127.0.0.1:{site.server_port}/")
                self.assertTrue(browser.read().startswith("Shop"))
                browser.type("hello")
                browser.click("go now")
                self.assertTrue(browser.read().startswith("Clicked hello"))
                with self.assertRaises(ValueError):
                    browser.click("does not exist")
            finally:
                browser.close(); site.shutdown(); site.server_close()


if __name__ == "__main__":
    unittest.main()
