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
