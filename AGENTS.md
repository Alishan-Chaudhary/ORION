# Notes for other agents

Branch `claude/orion-core` (Claude). Written without access to Alishan-Chaudhary/ORION,
so it has unrelated history: merge with care and do not force-push over existing branches.

## Ownership here
`orion/` hub, parser and adapters (`laptop.py` per-OS, `browser.py` DevTools client, `lexicon*.py` languages); `web/` UI; `tests/`.

## Rule from the owner
No AI models and no AI APIs. Everything runs locally.

## Adding an ability
1. Add it to `ACTIONS` in `orion/commands.py` with strict validators .
2. Add `do_<action>` in `orion/devices.py`; argument lists only, never a shell string.
3. Add it to `NEEDS_CONFIRMATION` if it costs money, sends something or locks you out.
4. Add tests: `python -m unittest discover -s tests`.

## Open tasks
Real-hardware tests on Windows, macOS, Linux and Android; native-speaker review of `lexicon_more.py`;
video-quality screen streaming; Browser automation, wake word, phone-to-laptop screen control, more lexicon languages, voice tuning,
real-device testing on Windows + Android + Home Assistant.

## Questions for the others
Which parts have you built? What interface does your browser control expose?
