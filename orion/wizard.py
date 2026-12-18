"""Guided setup: asks a few questions, writes config.json, starts Orion and opens it."""
import json
import re
import shlex
import shutil
import subprocess
import sys
import webbrowser
from pathlib import Path

from .browser import find_browser
from .install import plan
from .server import load_token

PROJECT = Path(__file__).resolve().parent.parent
NUMBER = re.compile(r"\+?\d{3,15}")
NAME = re.compile(r"[a-z0-9 ]{1,30}")
PHONE_APPS = {"youtube": "com.google.android.youtube", "whatsapp": "com.whatsapp",
              "chrome": "com.android.chrome", "maps": "com.google.android.apps.maps",
              "settings": "com.android.settings"}
LAPTOP_APPS = {
    "windows": {"notepad": ["notepad.exe"], "calculator": ["calc.exe"], "files": ["explorer.exe"],
                "chrome": ["cmd", "/c", "start", "", "chrome"]},
    "mac": {"calculator": ["open", "-a", "Calculator"], "notes": ["open", "-a", "Notes"],
            "safari": ["open", "-a", "Safari"], "chrome": ["open", "-a", "Google Chrome"]},
    "linux": {"calculator": ["gnome-calculator"], "files": ["xdg-open", "."], "browser": ["xdg-open", "https://"]},
}


def system_name():
    return {"win32": "windows", "darwin": "mac"}.get(sys.platform, "linux")


class Wizard:
    def __init__(self, ask=input, say=print, system=None, folder=PROJECT):
        self.ask, self.say, self.system, self.folder = ask, say, system or system_name(), Path(folder)

    def text(self, question, default=""):
        answer = self.ask(f"{question}{f' [{default}]' if default else ''}: ").strip()
        return answer or default

    def yes(self, question, default=True):
        answer = self.ask(f"{question} [{'Y/n' if default else 'y/N'}]: ").strip().lower()
        return default if not answer else answer.startswith("y")

    # ----- steps
    def check_tools(self):
        self.say("\nChecking what is installed on this laptop:")
        needs = {"adb": "Android phone control (download 'platform-tools' from developer.android.com/tools/releases/platform-tools)",
                 "scrcpy": "showing the phone screen on the laptop"}
        if self.system == "linux":
            needs.update({"xdotool": "mouse and keyboard from the phone (X11 only)",
                          "pactl": "volume control", "import": "screen sharing (install ImageMagick)"})
        if self.system == "mac":
            needs["cliclick"] = "mouse and keyboard from the phone (brew install cliclick)"
        for tool, why in needs.items():
            self.say(f"  {'found  ' if shutil.which(tool) else 'missing'}  {tool}: {why}")
        try:
            self.say(f"  found    browser: {find_browser()}")
        except ValueError:
            self.say("  missing  Chrome or Edge: needed for browser control")
        self.say("Missing items only switch off that one feature. You can install them later.")

    def ask_phone(self, config):
        while True:
            kind = self.text("\nWhat phone do you have? (android / iphone / both)", "android").lower()
            if kind in ("android", "iphone", "both"):
                break
            self.say("Please type android, iphone or both.")
        if kind == "iphone":
            config["phone_type"] = "ios"
            self.say("iPhone: calls work only from a Mac. Apple blocks the rest.")
        else:
            config["phone_type"] = "android"
            if kind == "both":
                self.say("Orion will control the Android phone (calls, apps, screen). It cannot control an "
                         "iPhone from a laptop, but the iPhone can still open the Orion page and send commands.")
        self.say("\nContacts Orion may call. Press Enter on the name to finish.")
        contacts = {}
        while True:
            name = self.text("  Contact name (e.g. mom)").lower()
            if not name:
                break
            if not NAME.fullmatch(name):
                self.say("  Use letters and numbers only.")
                continue
            number = self.text(f"  Phone number for {name} (with country code, e.g. +977...)")
            if NUMBER.fullmatch(number):
                contacts[name] = number
            else:
                self.say("  That is not a plain phone number, so I skipped it.")
        config["contacts"] = contacts
        if config["phone_type"] == "android" and self.yes("\nAdd common phone apps (YouTube, WhatsApp...)?"):
            config["phone_apps"] = dict(PHONE_APPS)

    def ask_rooms(self, config):
        self.say("\nRoom devices (light, TV, AC, fan...). Choose how they are controlled:")
        self.say("  1 = Home Assistant    2 = Wi-Fi devices with a web address (Tasmota, Shelly, ESP32)    3 = skip")
        choice = self.text("Choice", "3")
        if choice == "1":
            url = self.text("Home Assistant address", "http://homeassistant.local:8123")
            devices = {}
            for name in ("light", "tv", "ac"):
                entity = self.text(f"  Entity id for '{name}' (e.g. light.room, Enter to skip)")
                if entity:
                    devices[name] = entity
            config["home_assistant"] = {"url": url, "devices": devices}
            token = self.text("Home Assistant long-lived token (it is saved in ha-token.txt, Enter to skip)")
            if token:
                path = self.folder / "ha-token.txt"
                path.write_text(token + "\n")
                path.chmod(0o600)
        elif choice == "2":
            devices = {}
            self.say("Enter each device. Press Enter on the name to finish.")
            while True:
                name = self.text("  Device name (e.g. light)").lower()
                if not name:
                    break
                on, off = self.text("  Web address to turn ON"), self.text("  Web address to turn OFF")
                if re.match(r"https?://", on) and re.match(r"https?://", off):
                    devices[name] = {"on": on, "off": off}
                else:
                    self.say("  Addresses must start with http:// or https://, so I skipped it.")
            config["http_devices"] = devices

    def build_config(self):
        config = {"laptop_apps": LAPTOP_APPS[self.system], "routines": {
            "good night": ["turn off the light", "turn off the tv", "lock my laptop"]}}
        self.ask_phone(config)
        self.ask_rooms(config)
        return config

    def server_options(self):
        options = []
        if self.yes("\nLet your phone move this laptop's mouse and type? (--allow-input)", False):
            options.append("--allow-input")
        if self.yes("Let your phone see this laptop's screen? (--allow-screen)", False):
            options.append("--allow-screen")
        return options

    # ----- finish
    def finish(self, options):
        token = load_token()
        url = f"http://127.0.0.1:8765/#token={token}"
        if self.yes("\nStart Orion automatically every time you log in?"):
            path, text, start = plan(self.system, sys.executable, self.folder, options, Path.home())
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
            for argv in start:
                try:
                    subprocess.run(argv, check=False)
                except FileNotFoundError:
                    self.say("Could not start it right now; it will start at your next login.")
            self.say(f"Done: Orion starts at login ({path}) and is starting now.")
        else:
            subprocess.Popen([sys.executable, "-m", "orion.server"] + options, cwd=self.folder,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            self.say("Orion is running now. It will not start by itself next time "
                     "(run `python -m orion.install` for that).")
        self.say(f"\nYour access token: {token}\nKeep it private. It is saved in orion-token.txt.")
        self.say("Say or type 'stop orion' to stop it. Opening Orion in your browser...")
        webbrowser.open(url)
        self.say("\nTo use it from your phone: install Tailscale on both devices, then run\n"
                 "  tailscale serve 8765\non this laptop and open the address it shows on your phone.")

    def run(self):
        self.say("Orion setup. Press Enter to accept the answer in [brackets].")
        if sys.version_info < (3, 9):
            self.say("Orion needs Python 3.9 or newer. Please install it from python.org.")
            return 1
        self.check_tools()
        path = self.folder / "config.json"
        if path.exists() and self.yes("\nconfig.json already exists. Keep it?"):
            self.say("Keeping your existing config.json.")
        else:
            path.write_text(json.dumps(self.build_config(), indent=2, ensure_ascii=False), encoding="utf-8")
            self.say(f"Saved {path}")
        self.finish(self.server_options())
        return 0


def main():
    sys.exit(Wizard().run())
