"""Offline voice commands, written from scratch: no model, no internet, no library.

You record each phrase a few times. A new recording is compared with yours using
MFCC features and dynamic time warping, so any language works, but only for the
phrases you taught it, in your own voice.
"""
import array
import cmath
import json
import math
import os
from pathlib import Path

RATE, FRAME, HOP, BANDS, CEPS = 16000, 512, 320, 26, 13
MIN_SAMPLES, MAX_SAMPLES = RATE // 4, RATE * 4
THRESHOLD = 6.0   # larger distance = no match
MARGIN = 1.1      # the next-best phrase must be at least this many times further


def _fft(x):
    n = len(x)
    if n == 1:
        return x
    even, odd = _fft(x[0::2]), _fft(x[1::2])
    turned = [cmath.exp(-2j * math.pi * k / n) * odd[k] for k in range(n // 2)]
    return [e + t for e, t in zip(even, turned)] + [e - t for e, t in zip(even, turned)]


def _filters():
    mel = lambda f: 2595 * math.log10(1 + f / 700)
    hz = lambda m: 700 * (10 ** (m / 2595) - 1)
    top = mel(RATE / 2)
    points = [int((FRAME + 1) * hz(top * i / (BANDS + 1)) / RATE) for i in range(BANDS + 2)]
    result = []
    for left, mid, right in zip(points, points[1:], points[2:]):
        weights = [(k, (k - left) / max(mid - left, 1)) for k in range(left, mid)]
        weights += [(k, (right - k) / max(right - mid, 1)) for k in range(mid, right)]
        result.append(weights)
    return result


FILTERS = _filters()
WINDOW = [0.54 - 0.46 * math.cos(2 * math.pi * i / (FRAME - 1)) for i in range(FRAME)]
DCT = [[math.cos(math.pi * c * (b + 0.5) / BANDS) for b in range(BANDS)] for c in range(1, CEPS)]


def trim(samples):
    """Cut the silence before and after speech."""
    blocks = [samples[i:i + HOP] for i in range(0, len(samples) - HOP + 1, HOP)]
    loud = [math.sqrt(sum(s * s for s in b) / HOP) for b in blocks]
    if not loud or max(loud) < 300:
        raise ValueError("I heard only silence. Speak closer to the microphone.")
    limit = max(300, max(loud) * 0.08)
    voiced = [i for i, v in enumerate(loud) if v >= limit]
    return samples[voiced[0] * HOP:(voiced[-1] + 1) * HOP]


def features(pcm):
    """16 kHz mono 16-bit audio -> one list of 12 numbers per 20 ms."""
    samples = array.array("h")
    samples.frombytes(pcm[:len(pcm) // 2 * 2])
    if not MIN_SAMPLES <= len(samples) <= MAX_SAMPLES:
        raise ValueError("Record between a quarter of a second and 4 seconds.")
    speech = trim(samples)
    if len(speech) < MIN_SAMPLES:
        raise ValueError("That was too short. Say the whole phrase.")
    speech = [speech[0]] + [b - 0.97 * a for a, b in zip(speech, speech[1:])]
    frames = []
    for start in range(0, len(speech) - FRAME + 1, HOP):
        spectrum = _fft([s * w for s, w in zip(speech[start:start + FRAME], WINDOW)])
        power = [abs(v) ** 2 for v in spectrum[:FRAME // 2 + 1]]
        energy = [math.log(sum(power[k] * w for k, w in f) + 1) for f in FILTERS]
        frames.append([sum(e * c for e, c in zip(energy, row)) for row in DCT])
    # Removing the average cancels much of the difference between microphones.
    means = [sum(col) / len(frames) for col in zip(*frames)]
    return [[round(v - m, 3) for v, m in zip(frame, means)] for frame in frames]


def distance(a, b):
    """Dynamic time warping: compares speech said faster or slower."""
    if max(len(a), len(b)) > 2 * min(len(a), len(b)):
        return math.inf
    previous = [0.0] + [math.inf] * len(b)
    for x in a:
        current = [math.inf]
        for j, y in enumerate(b):
            current.append(math.dist(x, y) + min(previous[j], previous[j + 1], current[j]))
        previous = current
    return previous[-1] / (len(a) + len(b))


class VoiceBook:
    """Your recorded phrases: {command text: [recordings]}."""

    def __init__(self, path):
        self.path = Path(path)
        self.phrases = json.loads(self.path.read_text("utf-8")) if self.path.exists() else {}

    def teach(self, command, pcm):
        takes = (self.phrases.get(command, []) + [features(pcm)])[-5:]
        self.phrases[command] = takes
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(json.dumps(self.phrases), "utf-8")
        os.replace(temporary, self.path)
        return len(takes)

    def recognise(self, pcm):
        """Return the matching command, or None if unsure."""
        heard = features(pcm)
        scores = sorted((min(distance(heard, t) for t in takes), command)
                        for command, takes in self.phrases.items())
        if not scores or scores[0][0] > THRESHOLD:
            return None
        if len(scores) > 1 and scores[1][0] < scores[0][0] * MARGIN:
            return None
        return scores[0][1]
