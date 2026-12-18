# Orion: personal assistant (first version)

A small hub that runs on your Windows laptop. You talk or type to it from a web page.
Assumes an Android phone and room devices connected to Home Assistant.

## Try it safely (touches no devices)
    copy config.example.json config.json
    python -m orion.server --dry-run
Open http://127.0.0.1:8765 and paste the token printed in the terminal.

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
Nepali and Hindi (romanised and Devanagari), Spanish and French are built in, for example
`batti balau`, `tv band karo`, `enciende la luz`, `appelle mom`. Add more lines in
`orion/lexicon.py`. Coverage is small, nowhere near hundreds of languages.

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
Seeing the laptop screen on the phone (use Chrome Remote Desktop for now),
web page automation, iPhone and macOS support.
