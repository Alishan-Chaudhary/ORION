# Orion: personal assistant (first version)

A small hub that runs on your Windows laptop. You talk or type to it from a web page.
Assumes an Android phone and room devices connected to Home Assistant.

## Easy setup (start here)
1. Install Python 3.9+ from python.org (on Windows, tick "Add Python to PATH").
2. Double-click **Setup-Orion-Windows.bat** (Windows) or **Setup-Orion-Mac.command** (Mac), or run
   `sh setup-orion-linux.sh` (Linux). On a Mac, if it will not open, right-click it and choose Open.
3. Answer the questions (Enter accepts the answer in [brackets]). It checks your tools, writes
   `config.json`, can start Orion at every login, and opens the page already signed in.

## Try it safely (touches no devices)
    copy config.example.json config.json
    python -m orion.server --dry-run
Open http://127.0.0.1:8765 and paste the token printed in the terminal.

## Run it all the time
After `config.json` is set up: `python -m orion.install` (add `--args "--allow-input --allow-screen"`
for those features). Orion then starts by itself every time you log in and keeps the same access
token, saved in `orion-token.txt`. Say or type **"stop orion"** to stop it; it starts again at the
next login. To undo: `python -m orion.install --remove`.
The hub runs by itself, but the "hey orion" wake word listens through a web page, so keep the
Orion page open on your phone or laptop for that.

## Make it real
1. **Phone:** install Android platform-tools (`adb`) and `scrcpy`, turn on USB debugging,
   and accept the prompt on the phone. Check with `adb devices`.
2. **Room:** set up Home Assistant, add your TV, AC and lights, put their entity IDs in
   `config.json`, and set `ORION_HA_TOKEN` to a long-lived access token.
3. **Voice:** type a command, press "Teach this phrase" and say it, 3 times. Say it in any
   language. Typed commands are English only.
4. **From your phone:** put both devices on Tailscale and run `tailscale serve 8765` on the
   laptop. You get a private HTTPS address, which the phone's microphone needs.
   Do not forward a port on your router.
5. Set `ORION_TOKEN` (24+ random characters) to keep the same token between restarts.

## Other languages (typed, offline)
About 30 are built in (Spanish, French, German, Italian, Portuguese, Dutch, Swedish, Greek, Romanian,
Russian, Ukrainian, Polish, Czech, Turkish, Indonesian, Vietnamese, Swahili, Arabic, Persian,
Hebrew, Urdu, Hindi, Nepali, Bengali, Thai, Japanese, Korean, Chinese). Examples: `schalte das
licht ein`, `включи свет`, `关灯`, `ışığı kapat`, `tv band karo`.
- They only cover on, off, open and call, and were written without native-speaker review.
- Contact, app and device names must match your `config.json` keys. "light" works in every language.
- Add or fix lines in `orion/lexicon_more.py` and `orion/lexicon.py`.
- This is not "hundreds of languages". For any other language, teach phrases by voice.

## Routines
In `config.json`, `"routines": {"good night": ["turn off the light", "lock my laptop"]}`.
Say or type the routine name. Calls and locking still ask for Confirm.

## Wake word
Teach the phrase `hey orion` (type it, press Teach, say it 3 times). Then press
"Always listen": Orion ignores everything until it hears the wake phrase, then takes one command
within 8 seconds. Works only while that browser tab stays open. Untested with real speech.

## Phone as trackpad
Start with `python -m orion.server --allow-input` (off by default). Open "Phone as laptop
trackpad" on the page: drag to move, tap to click, scroll, arrow keys, typed text. Small moves
only; no shortcuts such as Win+R. Written for Windows, not yet tried on real hardware.
This does not show the laptop screen. Use it while looking at the laptop.

## Laptop screen on your phone
Start with `--allow-screen` (and `--allow-input` to tap to click). Open "Laptop screen" on the page:
a fresh picture every second, and tapping it clicks that spot. Always use the private HTTPS address
(Tailscale); the screen can show passwords.

## Browser automation
Say: `go to example.com`, `search for cats in the browser`, `click login`, `type hello`,
`press enter`, `scroll down`, `go back`, `read the page`.
Orion opens its own Chrome or Edge window with its own profile folder (`browser-profile/`; sign in
once there). It never types into password boxes, only opens http/https pages, and asks you to
Confirm before pressing Enter or clicking buttons like buy, pay, send, delete, submit.
It needs Chrome or Edge installed (set `browser_path` if it is not found).

## What works on what
| | Windows | macOS | Linux (X11) |
|---|---|---|---|
| Open apps, lock, volume | yes | yes (lock sleeps the display) | yes (needs `pactl`) |
| Trackpad and keyboard | yes | needs `cliclick`, no scroll | needs `xdotool` |
| Screen on phone | yes | yes | needs ImageMagick (`import`) or `grim` |

| Phone | Calls | Open apps / show screen |
|---|---|---|
| Android | `adb` | `adb`, `scrcpy` |
| iPhone | only from a Mac, through Continuity | not possible; Apple blocks it |

Room devices: Home Assistant (anything it supports), or plain web-request devices (Tasmota, Shelly,
ESP32 like your DeskBot) with `"http_devices"` in `config.json`. Infrared-only TVs and ACs need an
IR blaster that Home Assistant or an ESP32 can drive. Wayland on Linux blocks `xdotool`.

## Say
call mom · use mobile · open youtube on my phone · open notepad · lock my laptop ·
volume up · search for weather · turn on the light · set AC to 24

## Security: what it does and doesn't do
- Does: access token, lockout after 5 wrong tries, fixed list of actions, only contacts and
  apps you listed, confirmation before calls and locking, local-only by default.
- Doesn't: it is not "unhackable". Anyone with your token controls these devices, USB
  debugging trusts your laptop fully, and there is no security audit.
- Privacy: no AI model or cloud AI service is used. Your recordings are turned into numbers
  and kept in `voice.json` on the laptop. Web search and some smart devices still use the internet.
- The access token is a password made on your laptop. It costs nothing and is not an AI token.

## Voice limits
Offline voice matching is written from scratch. It knows only phrases you taught, in your voice,
works best in a quiet room, and can mishear. It is tested with tones, not real speech yet. If it
is wrong too often, adjust `THRESHOLD` and `MARGIN` in `orion/voice.py`.

## Not built yet
Hundreds of languages, real-device testing, a proper security audit, and iPhone app control (Apple blocks it).
