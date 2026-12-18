"""The only code that touches real devices. No shell strings are ever built."""
import json
import re
import urllib.parse
import urllib.request
import webbrowser

from .browser import Browser, check_url
from .laptop import Laptop

PHONE_NUMBER = re.compile(r"\+?\d{3,15}")
PACKAGE = re.compile(r"[A-Za-z][\w]*(\.[A-Za-z][\w]*)+")
SERIAL = re.compile(r"[\w.:\-]{3,60}")


def check_input(event):
    """Return a clean remote-input event, or None. Small moves only, no shortcuts."""
    if not isinstance(event, dict):
        return None
    kind = event.get("kind")
    number = lambda v, lo, hi: type(v) is int and lo <= v <= hi
    keys = set(event)
    if kind == "move" and keys == {"kind", "dx", "dy"} and number(event["dx"], -300, 300) \
            and number(event["dy"], -300, 300):
        return event
    if kind == "click_at" and keys == {"kind", "x", "y"} and number(event["x"], 0, 1000) \
            and number(event["y"], 0, 1000):
        return event
    if kind == "click" and keys == {"kind", "button"} and event["button"] in ("left", "right"):
        return event
    if kind == "scroll" and keys == {"kind", "amount"} and number(event["amount"], -20, 20):
        return event
    if kind == "key" and keys == {"kind", "key"} and event["key"] in ("enter", "backspace", "esc", "tab",
                                                                      "space", "left", "up", "right", "down"):
        return event
    if kind == "text" and keys == {"kind", "text"} and isinstance(event["text"], str) \
            and 0 < len(event["text"]) <= 100 and event["text"].isprintable():
        return event
    return None


class Devices:
    def __init__(self, config, ha_token="", dry_run=False, laptop=None):
        self.config, self.ha_token, self.dry_run = config, ha_token, dry_run
        self.laptop = laptop or Laptop(dry_run=dry_run)
        self._browser = None

    def run(self, intent):
        action, args = intent["action"], intent["args"]
        return getattr(self, "do_" + action)(**args)

    def _lookup(self, table, name, kind):
        value = table.get(name.strip().lower())
        if value is None:
            raise ValueError(f"I don't have a {kind} called '{name}'. Add it to config.json.")
        return value

    @property
    def browser(self):
        if self._browser is None:
            self._browser = Browser(self.config.get("browser_path"), "browser-profile",
                                    self.config.get("browser_args", []),
                                    bool(self.config.get("browser_headless", False)))
        return self._browser

    # ----- phone: Android through adb; iPhone as far as Apple allows
    def _phone_is_ios(self):
        return str(self.config.get("phone_type", "android")).lower() in ("ios", "iphone")

    def _adb(self, *args):
        serial = self.config.get("adb_serial")
        prefix = ["adb"]
        if serial:
            if not SERIAL.fullmatch(serial):
                raise ValueError("adb_serial in config.json is not valid.")
            prefix += ["-s", serial]
        self.laptop.run(prefix + list(args))

    def do_call(self, contact):
        number = self._lookup(self.config.get("contacts", {}), contact, "contact")
        if not PHONE_NUMBER.fullmatch(number):
            raise ValueError("That contact's number is not a plain phone number.")
        if self._phone_is_ios():
            if self.laptop.system != "mac":
                raise ValueError("Apple only lets a Mac place iPhone calls (Continuity). "
                                 "On this laptop, use the iPhone itself.")
            self.laptop.run(["open", "tel:" + number])
            return f"Calling {contact} through your iPhone."
        self._adb("shell", "am", "start", "-a", "android.intent.action.CALL", "-d", "tel:" + number)
        return f"Calling {contact}."

    def do_phone_open(self, app):
        if self._phone_is_ios():
            raise ValueError("Apple does not let another device open apps on an iPhone. "
                             "Use an iPhone Shortcut or open the app by hand.")
        package = self._lookup(self.config.get("phone_apps", {}), app, "phone app")
        if not PACKAGE.fullmatch(package):
            raise ValueError("That app's package name is not valid.")
        self._adb("shell", "monkey", "-p", package, "-c", "android.intent.category.LAUNCHER", "1")
        return f"Opening {app} on your phone."

    def do_phone_mirror(self):
        if self._phone_is_ios():
            raise ValueError("iPhone screens can only be shown through AirPlay or QuickTime on a Mac.")
        self.laptop.run(["scrcpy"], wait=False)
        return "Showing your phone on the laptop."

    # ----- laptop
    def do_laptop_open(self, app):
        self.laptop.open(self._lookup(self.config.get("laptop_apps", {}), app, "laptop app"))
        return f"Opening {app}."

    def do_laptop_lock(self):
        self.laptop.lock()
        return "Laptop locked."

    def do_volume(self, direction):
        self.laptop.volume(direction)
        return f"Volume {direction}."

    def do_web_search(self, query):
        if not self.dry_run:
            webbrowser.open("https://www.google.com/search?q=" + urllib.parse.quote_plus(query))
        return f"Searching for {query}."

    def remote_input(self, event):
        kind, laptop = event["kind"], self.laptop
        if kind == "move":
            laptop.move(event["dx"], event["dy"])
        elif kind == "click_at":
            laptop.click_at(event["x"], event["y"])
        elif kind == "click":
            laptop.click(event["button"])
        elif kind == "scroll":
            laptop.scroll(event["amount"])
        elif kind == "key":
            laptop.key(event["key"])
        else:
            laptop.text(event["text"])

    # ----- browser (its own window and profile)
    def do_browser_open(self, url):
        url = check_url(url)
        if not self.dry_run:
            self.browser.open(url)
        return f"Opening {urllib.parse.urlsplit(url).hostname}."

    def do_browser_search(self, query):
        if not self.dry_run:
            self.browser.open("https://duckduckgo.com/?q=" + urllib.parse.quote_plus(query))
        return f"Searching for {query}."

    def do_browser_click(self, text):
        if not self.dry_run:
            self.browser.click(text)
        return f"Clicked {text}."

    def do_browser_type(self, text):
        if not self.dry_run:
            self.browser.type(text)
        return "Typed."

    def do_browser_press(self, key):
        if not self.dry_run:
            self.browser.press_enter()
        return "Pressed Enter."

    def do_browser_scroll(self, direction):
        if not self.dry_run:
            self.browser.scroll(direction)
        return f"Scrolled {direction}."

    def do_browser_back(self):
        if not self.dry_run:
            self.browser.back()
        return "Went back."

    def do_browser_read(self):
        return "(dry run: page text would be read here)" if self.dry_run else self.browser.read()

    # ----- room devices: plain HTTP (Tasmota, Shelly, ESP32...) or Home Assistant
    def _get(self, url):
        if not re.match(r"https?://", url):
            raise ValueError("Device addresses in config.json must start with http:// or https://")
        if not self.dry_run:
            urllib.request.urlopen(url, timeout=10).close()

    def _home(self, domain, service, data):
        home = self.config.get("home_assistant", {})
        if self.dry_run:
            return
        if not self.ha_token:
            raise ValueError("Set ORION_HA_TOKEN to control room devices.")
        request = urllib.request.Request(
            f"{home['url'].rstrip('/')}/api/services/{domain}/{service}",
            json.dumps(data).encode(),
            {"Authorization": "Bearer " + self.ha_token, "Content-Type": "application/json"})
        urllib.request.urlopen(request, timeout=10).close()

    def do_device_power(self, device, state):
        name = device.strip().lower()
        direct = self.config.get("http_devices", {}).get(name)
        if direct and state in direct:
            self._get(direct[state])
            return f"Turned {state} the {device}."
        devices = self.config.get("home_assistant", {}).get("devices", {})
        entity = self._lookup(devices, device, "room device")
        self._home(entity.split(".")[0], "turn_" + state, {"entity_id": entity})
        return f"Turned {state} the {device}."

    def do_set_temperature(self, celsius):
        direct = self.config.get("http_devices", {}).get("ac", {})
        if "temperature" in direct:
            self._get(direct["temperature"].replace("{celsius}", str(celsius)))
            return f"AC set to {celsius} degrees."
        devices = self.config.get("home_assistant", {}).get("devices", {})
        entity = self._lookup(devices, "ac", "room device")
        self._home("climate", "set_temperature", {"entity_id": entity, "temperature": celsius})
        return f"AC set to {celsius} degrees."
