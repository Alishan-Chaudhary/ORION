"""Turn a sentence into one allowlisted intent: {"action": str, "args": dict}.

Nothing outside ACTIONS can ever run, whatever the parser or model returns.
"""
import json
import re
import urllib.request

# action -> {argument name: validator}
_text = lambda v: isinstance(v, str) and 0 < len(v) <= 100
ACTIONS = {
    "call": {"contact": _text},
    "phone_open": {"app": _text},
    "phone_mirror": {},
    "laptop_open": {"app": _text},
    "laptop_lock": {},
    "volume": {"direction": lambda v: v in ("up", "down", "mute")},
    "web_search": {"query": _text},
    "device_power": {"device": _text, "state": lambda v: v in ("on", "off")},
    "set_temperature": {"celsius": lambda v: type(v) is int and 16 <= v <= 30},
}

# Actions that always wait for a tap on "Confirm".
NEEDS_CONFIRMATION = {"call", "laptop_lock"}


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
    for pattern, build in _RULES:
        match = re.fullmatch(pattern, text)
        if match:
            action, args = build(match)
            return validate({"action": action, "args": args})
    return None


def parse_with_claude(text, api_key, model, names):
    """Understand other languages. `names` are the configured contact/app/device keys."""
    system = (
        "You map a spoken command, in any language, to one JSON object "
        '{"action": ..., "args": {...}}. Allowed: call{contact}, phone_open{app}, '
        "phone_mirror{}, laptop_open{app}, laptop_lock{}, volume{direction: up|down|mute}, "
        "web_search{query}, device_power{device, state: on|off}, "
        "set_temperature{celsius: integer 16-30}. "
        f"Use these exact names for contacts, apps and devices: {json.dumps(names)}. "
        'If nothing fits or you are unsure, answer {"action": "none"}. JSON only.'
    )
    body = {"model": model, "max_tokens": 200, "system": system,
            "messages": [{"role": "user", "content": text}]}
    request = urllib.request.Request(
        "https://api.anthropic.com/v1/messages", json.dumps(body).encode(),
        {"x-api-key": api_key, "anthropic-version": "2023-06-01",
         "content-type": "application/json"})
    with urllib.request.urlopen(request, timeout=20) as response:
        reply = json.load(response)
    answer = "".join(b.get("text", "") for b in reply["content"])
    found = re.search(r"\{.*\}", answer, re.S)
    return validate(json.loads(found[0])) if found else None
