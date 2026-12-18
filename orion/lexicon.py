"""Offline phrase tables: other languages -> the English commands the parser knows.

Plain data, no model. Add your own language by adding lines. Each line is
(regex on lowercase text, English template). {1}, {2} are the regex groups.
Contact, app and device names are kept exactly as you said them.
"""
import re

PHRASES = [
    # Nepali / Hindi (romanised)
    (r"(.+) (?:lai )?(?:phone|call|fon) (?:gara|garnu|karo|kar)", "call {1}"),
    (r"(?:batti|light|bijuli) (?:balau|jalau|jalao|chalu karo|on karo|on gara)", "turn on the light"),
    (r"(?:batti|light|bijuli) (?:nibhau|bujhau|bujhao|band karo|off karo|off gara)", "turn off the light"),
    (r"(?:tv|television) (?:chalau|chalao|on karo|on gara)", "turn on the tv"),
    (r"(?:tv|television) (?:band gara|band karo|off karo|off gara)", "turn off the tv"),
    (r"(?:ac|a\.c\.) (?:chalau|chalao|on karo|on gara)", "turn on the ac"),
    (r"(?:ac|a\.c\.) (?:band gara|band karo|off karo|off gara)", "turn off the ac"),
    (r"(?:ac|temperature) (\d+) (?:ma|par) (?:set )?(?:gara|karo)", "set ac to {1}"),
    (r"(.+) (?:kholau|kholo|khola)", "open {1}"),
    (r"laptop (?:lock gara|lock karo)", "lock my laptop"),
    (r"awaj (?:badhau|badhao|badhao)", "volume up"),
    (r"awaj (?:ghatau|kam karo)", "volume down"),
    # Devanagari
    (r"(?:बत्ती|लाइट) (?:बाल|जला|चालू)(?:उ|ओ|ऊ)?.*", "turn on the light"),
    (r"(?:बत्ती|लाइट) (?:निभा|बुझा|बंद)(?:उ|ओ|ऊ)?.*", "turn off the light"),
    (r"(?:टीवी) (?:चलाउ|चलाओ|चालू).*", "turn on the tv"),
    (r"(?:टीवी) (?:बन्द|बंद).*", "turn off the tv"),
    # Spanish
    (r"llama(?:r)? a (.+)", "call {1}"),
    (r"(?:enciende|prende) (?:la |el )?(.+)", "turn on {1}"),
    (r"apaga (?:la |el )?(.+)", "turn off {1}"),
    (r"abre (.+)", "open {1}"),
    (r"sube el volumen", "volume up"),
    (r"baja el volumen", "volume down"),
    # French
    (r"appelle (.+)", "call {1}"),
    (r"allume (?:la |le |l')?(.+)", "turn on {1}"),
    (r"[eé]teins (?:la |le |l')?(.+)", "turn off {1}"),
    (r"ouvre (.+)", "open {1}"),
]
_COMPILED = [(re.compile(p), t) for p, t in PHRASES]


def to_english(text):
    """Return an English command for text in a known language, else None."""
    text = re.sub(r"\s+", " ", text.strip().lower()).rstrip(".!?।")
    for pattern, template in _COMPILED:
        match = pattern.fullmatch(text)
        if match:
            return template.format(*([""] + [g.strip() for g in match.groups()]))
    return None
