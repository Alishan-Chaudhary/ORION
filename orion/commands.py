"""Turn a sentence into one allowlisted intent: {"action": str, "args": dict}.

Nothing outside ACTIONS can ever run, whatever was typed or heard.
"""
import re

from .lexicon import to_english

# action -> {argument name: validator}
_text = lambda v: isinstance(v, str) and 0 < len(v) <= 100
_url = lambda v: isinstance(v, str) and 0 < len(v) <= 300
ACTIONS = {
    "call": {"contact": _text},
    "phone_open": {"app": _text},
    "phone_mirror": {},
    "laptop_open": {"app": _text},
    "laptop_lock": {},
    "volume": {"direction": lambda v: v in ("up", "down", "mute")},
    "web_search": {"query": _text},
    "device_power": {"device": _text, "state": lambda v: v in ("on", "off")},
    "orion_stop": {},
    "browser_open": {"url": _url},
    "browser_search": {"query": _text},
    "browser_click": {"text": _text},
    "browser_type": {"text": _text},
    "browser_press": {"key": lambda v: v == "enter"},
    "browser_scroll": {"direction": lambda v: v in ("up", "down")},
    "browser_back": {},
    "browser_read": {},
    "set_temperature": {"celsius": lambda v: type(v) is int and 16 <= v <= 30},
}

# Actions that always wait for a tap on "Confirm".
NEEDS_CONFIRMATION = {"call", "laptop_lock", "browser_press"}
RISKY_WORDS = ("buy", "pay", "purchase", "order", "delete", "remove", "send", "submit", "confirm",
               "transfer", "checkout", "check out", "sign out", "log out", "post", "publish")


def needs_confirmation(intent):
    """Calls, locking, pressing Enter, and clicks on risky-sounding buttons wait for a tap."""
    if intent["action"] in NEEDS_CONFIRMATION:
        return True
    if intent["action"] == "browser_click":
        return any(word in intent["args"]["text"].lower() for word in RISKY_WORDS)
    return False


def validate(intent):
    """Return a clean intent, or None if it is not exactly what we allow."""
    if not isinstance(intent, dict):
        return None
    action, args = intent.get("action"), intent.get("args", {})
    if not isinstance(action, str) or action not in ACTIONS or not isinstance(args, dict):
        return None
    spec = ACTIONS[action]
    if set(args) != set(spec) or not all(check(args[k]) for k, check in spec.items()):
        return None
    return {"action": action, "args": args}


_RULES = [
    (r"(?:stop|quit|exit|shut ?down)(?: orion)?", lambda m: ("orion_stop", {})),
    (r"(?:go to|browse to|visit) (.+)", lambda m: ("browser_open", {"url": m[1]})),
    (r"search (?:for )?(.+) (?:in|on) (?:the )?browser", lambda m: ("browser_search", {"query": m[1]})),
    (r"click (?:on )?(?:the )?(.+?)(?: button| link)?", lambda m: ("browser_click", {"text": m[1]})),
    (r"type (.+)", lambda m: ("browser_type", {"text": m[1]})),
    (r"press enter", lambda m: ("browser_press", {"key": "enter"})),
    (r"scroll (up|down)", lambda m: ("browser_scroll", {"direction": m[1]})),
    (r"go back", lambda m: ("browser_back", {})),
    (r"read (?:the )?page", lambda m: ("browser_read", {})),
    (r"(?:call|phone|dial) (.+)", lambda m: ("call", {"contact": m[1]})),
    (r"use (?:the |my )?(?:mobile|phone)", lambda m: ("phone_mirror", {})),
    (r"open (.+) on (?:the |my )?(?:mobile|phone)", lambda m: ("phone_open", {"app": m[1]})),
    (r"open (.+?)(?: on (?:the |my )?laptop)?", lambda m: ("laptop_open", {"app": m[1]})),
    (r"lock (?:the |my )?laptop", lambda m: ("laptop_lock", {})),
    (r"volume (up|down|mute)", lambda m: ("volume", {"direction": m[1]})),
    (r"search (?:for )?(.+)", lambda m: ("web_search", {"query": m[1]})),
    (r"(?:turn|switch) (on|off) (?:the )?(.+)", lambda m: ("device_power", {"device": m[2], "state": m[1]})),
    (r"(?:turn|switch) (?:the )?(.+) (on|off)", lambda m: ("device_power", {"device": m[1], "state": m[2]})),
    (r"set (?:the )?(?:ac|temperature) to (\d+)(?: degrees)?", lambda m: ("set_temperature", {"celsius": int(m[1])})),
]


def parse_english(text):
    """Offline rules. Works with no internet and no API key."""
    text = re.sub(r"\s+", " ", text.strip().lower()).rstrip(".!?")
    text = re.sub(r"^(?:hey |ok )?orion[, ]+", "", text)
    for candidate in (text, to_english(text)):
        for pattern, build in _RULES:
            match = candidate and re.fullmatch(pattern, candidate)
            if match:
                action, args = build(match)
                return validate({"action": action, "args": args})
    return None
