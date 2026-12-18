"""The only code that touches real devices. No shell strings are ever built."""
import json
import re
import subprocess
import sys
import urllib.parse
import urllib.request
import webbrowser

PHONE_NUMBER = re.compile(r"\+?\d{3,15}")
PACKAGE = re.compile(r"[A-Za-z][\w]*(\.[A-Za-z][\w]*)+")


KEYS = {"enter": 0x0D, "backspace": 0x08, "esc": 0x1B, "tab": 0x09, "space": 0x20,
        "left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28}


def check_input(event):
    """Return a clean remote-input event, or None. Small moves only, no shortcuts."""
    if not isinstance(event, dict):
        return None
    kind = event.get("kind")
    number = lambda v, lo, hi: type(v) is int and lo <= v <= hi
    if kind == "move" and set(event) == {"kind", "dx", "dy"} and number(event["dx"], -300, 300) \
            and number(event["dy"], -300, 300):
        return event
    if kind == "click" and set(event) == {"kind", "button"} and event["button"] in ("left", "right"):
        return event
    if kind == "scroll" and set(event) == {"kind", "amount"} and number(event["amount"], -20, 20):
        return event
    if kind == "key" and set(event) == {"kind", "key"} and event["key"] in KEYS:
        return event
    if kind == "text" and set(event) == {"kind", "text"} and isinstance(event["text"], str) \
            and 0 < len(event["text"]) <= 100 and event["text"].isprintable():
        return event
    return None


class Devices:
    def __init__(self, config, ha_token="", dry_run=False):
        self.config, self.ha_token, self.dry_run = config, ha_token, dry_run

    def run(self, intent):
        action, args = intent["action"], intent["args"]
        return getattr(self, "do_" + action)(**args)

    def _lookup(self, table, name, kind):
        value = table.get(name.strip().lower())
        if value is None:
            raise ValueError(f"I don't have a {kind} called '{name}'. Add it to config.json.")
        return value

    def _exec(self, argv, wait=True):
        if self.dry_run:
            return
        if wait:
            subprocess.run(argv, check=True, timeout=20, capture_output=True)
        else:
            subprocess.Popen(argv)

    # Phone (Android, through adb)
    def do_call(self, contact):
        number = self._lookup(self.config.get("contacts", {}), contact, "contact")
        if not PHONE_NUMBER.fullmatch(number):
            raise ValueError("That contact's number is not a plain phone number.")
        self._exec(["adb", "shell", "am", "start", "-a", "android.intent.action.CALL",
                    "-d", "tel:" + number])
        return f"Calling {contact}."

    def do_phone_open(self, app):
        package = self._lookup(self.config.get("phone_apps", {}), app, "phone app")
        if not PACKAGE.fullmatch(package):
            raise ValueError("That app's package name is not valid.")
        self._exec(["adb", "shell", "monkey", "-p", package, "-c",
                    "android.intent.category.LAUNCHER", "1"])
        return f"Opening {app} on your phone."

    def do_phone_mirror(self):
        self._exec(["scrcpy"], wait=False)
        return "Showing your phone on the laptop."

    # Laptop (Windows)
    def do_laptop_open(self, app):
        argv = self._lookup(self.config.get("laptop_apps", {}), app, "laptop app")
        self._exec(argv, wait=False)
        return f"Opening {app}."

    def do_laptop_lock(self):
        self._exec(["rundll32.exe", "user32.dll,LockWorkStation"])
        return "Laptop locked."

    def do_volume(self, direction):
        if not self.dry_run:
            if sys.platform != "win32":
                raise ValueError("Volume control is only written for Windows so far.")
            import ctypes
            key = {"mute": 0xAD, "down": 0xAE, "up": 0xAF}[direction]
            ctypes.windll.user32.keybd_event(key, 0, 0, 0)
            ctypes.windll.user32.keybd_event(key, 0, 2, 0)
        return f"Volume {direction}."

    def do_web_search(self, query):
        if not self.dry_run:
            webbrowser.open("https://www.google.com/search?q=" + urllib.parse.quote_plus(query))
        return f"Searching for {query}."

    def remote_input(self, event):
        """Phone as trackpad and keyboard for the laptop (Windows only, untested on hardware)."""
        if self.dry_run:
            return
        if sys.platform != "win32":
            raise ValueError("Remote mouse and keyboard are only written for Windows so far.")
        import ctypes
        user32 = ctypes.windll.user32
        kind = event["kind"]
        if kind == "move":
            user32.mouse_event(0x0001, event["dx"], event["dy"], 0, 0)
        elif kind == "click":
            down, up = (0x0002, 0x0004) if event["button"] == "left" else (0x0008, 0x0010)
            user32.mouse_event(down, 0, 0, 0, 0)
            user32.mouse_event(up, 0, 0, 0, 0)
        elif kind == "scroll":
            user32.mouse_event(0x0800, 0, 0, event["amount"] * 120, 0)
        elif kind == "key":
            user32.keybd_event(KEYS[event["key"]], 0, 0, 0)
            user32.keybd_event(KEYS[event["key"]], 0, 2, 0)
        else:
            for char in event["text"]:
                for flags in (0x0004, 0x0004 | 0x0002):
                    user32.keybd_event(0, ord(char) if ord(char) < 0x10000 else 63, flags, 0)

    # Room devices (Home Assistant)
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
        devices = self.config.get("home_assistant", {}).get("devices", {})
        entity = self._lookup(devices, device, "room device")
        self._home(entity.split(".")[0], "turn_" + state, {"entity_id": entity})
        return f"Turned {state} the {device}."

    def do_set_temperature(self, celsius):
        devices = self.config.get("home_assistant", {}).get("devices", {})
        entity = self._lookup(devices, "ac", "room device")
        self._home("climate", "set_temperature", {"entity_id": entity, "temperature": celsius})
        return f"AC set to {celsius} degrees."
