"""Make Orion start by itself when you log in:  python -m orion.install   (undo: --remove)

Windows: a file in your Startup folder.  macOS: a LaunchAgent.  Linux: a systemd user service.
Saying "stop orion" ends it for that session; it starts again at your next login.
"""
import argparse
import os
import plistlib
import shlex
import subprocess
import sys
from pathlib import Path

from .server import load_token

PROJECT = Path(__file__).resolve().parent.parent


def plan(system, python, project, args, home):
    """Return (file path, file text, [commands to start it now]). Pure, so it can be tested."""
    project, home = Path(project), Path(home)
    command = [python, "-m", "orion.server"] + args
    if system == "windows":
        python = python.replace("python.exe", "pythonw.exe")
        path = home / "AppData/Roaming/Microsoft/Windows/Start Menu/Programs/Startup/Orion.bat"
        quoted = " ".join(f'"{part}"' if " " in part else part for part in [python, "-m", "orion.server"] + args)
        return path, f'@echo off\r\ncd /d "{project}"\r\nstart "" /B {quoted}\r\n', [["cmd", "/c", str(path)]]
    if system == "mac":
        path = home / "Library/LaunchAgents/com.orion.assistant.plist"
        text = plistlib.dumps({"Label": "com.orion.assistant", "ProgramArguments": command,
                               "WorkingDirectory": str(project), "RunAtLoad": True,
                               "KeepAlive": {"SuccessfulExit": False},
                               "StandardErrorPath": str(project / "orion.err")}).decode()
        return path, text, [["launchctl", "load", "-w", str(path)]]
    path = home / ".config/systemd/user/orion.service"
    text = (f"[Unit]\nDescription=Orion assistant\n\n[Service]\nWorkingDirectory={project}\n"
            f"ExecStart={' '.join(shlex.quote(part) for part in command)}\n"
            "Restart=on-failure\n\n[Install]\nWantedBy=default.target\n")
    return path, text, [["systemctl", "--user", "daemon-reload"], ["systemctl", "--user", "enable", "--now", "orion"]]


def main():
    parser = argparse.ArgumentParser(description="Start Orion automatically at login")
    parser.add_argument("--remove", action="store_true", help="undo")
    parser.add_argument("--args", default="", help='extra options, e.g. "--allow-input --allow-screen"')
    options = parser.parse_args()
    system = {"win32": "windows", "darwin": "mac"}.get(sys.platform, "linux")
    extra = shlex.split(options.args, posix=system != "windows")
    path, text, start = plan(system, sys.executable, PROJECT, extra, Path.home())
    if options.remove:
        stop = {"mac": [["launchctl", "unload", str(path)]],
                "linux": [["systemctl", "--user", "disable", "--now", "orion"]]}.get(system, [])
        for argv in stop:
            subprocess.run(argv)
        path.unlink(missing_ok=True)
        print("Orion will no longer start at login.")
        return
    if not (PROJECT / "config.json").exists():
        sys.exit("Create config.json first (copy config.example.json), then run this again.")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    token = load_token()
    for argv in start:
        try:
            subprocess.run(argv, check=False)
        except FileNotFoundError:
            print("Could not start it now; it will start at your next login.")
    print(f"Orion now starts at login ({path}).")
    print(f"Open http://127.0.0.1:8765 and use this access token (also saved in {PROJECT / 'orion-token.txt'}):")
    print(token)


if __name__ == "__main__":
    main()
