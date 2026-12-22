"""A small generative composer: original themes, played by synthesised instruments, fitted to scene length and mood."""
from __future__ import annotations
import numpy as np
from .dsp import SR, filt, limit

TAU = 2 * np.pi
MOODS = {  # bpm, root MIDI, scale, chord roots by degree, swing
    "playful": (126, 60, (0, 2, 4, 5, 7, 9, 11), (0, 5, 3, 4, 0, 3, 1, 4), .16),
    "gentle": (84, 57, (0, 2, 4, 5, 7, 9, 11), (0, 4, 5, 3, 0, 2, 3, 4), .0),
    "tense": (112, 57, (0, 2, 3, 5, 7, 8, 10), (0, 0, 5, 4, 0, 3, 5, 4), .0),
    "epic": (96, 50, (0, 2, 3, 5, 7, 8, 10), (0, 5, 2, 6, 0, 5, 3, 4), .0)}


def hz(m):
    return 440 * 2 ** ((m - 69) / 12)


def pluck(f, d, bright=.5, rng=None):
    """Karplus-Strong string, used for ukulele and pizzicato."""
    n, p = int(d * SR), max(2, int(SR / f))
    from scipy.signal import lfilter
    x = np.zeros(n)
    x[:p] = (rng or np.random.default_rng(1)).uniform(-1, 1, p)[: min(p, n)]
    a = np.zeros(p + 2)
    a[0] = 1
    k = .5 * (.994 if bright > .4 else .982)
    a[p], a[p + 1] = -k, -k
    y = lfilter([1], a, x)
    return y * np.minimum(1, (n - np.arange(n)) / (.02 * SR)) * .5


def bell(f, d):
    t = np.arange(int(d * SR)) / SR
    return (np.sin(TAU * f * t) * np.exp(-t * 5) + .35 * np.sin(TAU * f * 3.93 * t) * np.exp(-t * 13) + .12 * np.sin(TAU * f * 9.2 * t) * np.exp(-t * 26)) * .45


def pad(f, d):
    t = np.arange(int(d * SR)) / SR
    x = sum(np.sin(TAU * f * h * t * (1 + dt) + h) / h ** 1.6 for h in (1, 2, 3, 4) for dt in (-.0022, .0022))
    return x * np.minimum(1, t / .35) * np.minimum(1, (d - t) / .4).clip(0) * .13


def reed(f, d):
    """Clarinet-like lead: odd harmonics and a little vibrato."""
    t = np.arange(int(d * SR)) / SR
    ph = TAU * f * t + .06 * f / 440 * np.sin(TAU * 5.2 * t) * np.minimum(1, t / .3) * 6
    x = sum(np.sin(h * ph) / h ** 1.35 for h in (1, 3, 5, 7))
    return np.tanh(x) * np.minimum(1, t / .03) * np.minimum(1, (d - t) / .05).clip(0) * .22


def drum(kind, rng):
    t = np.arange(int(.22 * SR)) / SR
    if kind == "kick":
        return np.sin(TAU * (52 * t + 4 * (1 - np.exp(-t * 30)))) * np.exp(-t * 17) * .8
    if kind == "shake":
        return filt(rng.standard_normal(len(t)), "highpass", 6500) * np.exp(-t * 48) * .16
    return filt(rng.standard_normal(len(t)), "bandpass", [900, 5200]) * np.exp(-t * 26) * .30


def compose(mood: str, duration: float, seed: int = 1, intensity=None) -> np.ndarray:
    """Stereo music for `duration` seconds. intensity: optional list of (t0, t1, level 0..1) for action passages."""
    rng = np.random.default_rng(seed)
    bpm, root, scale, prog, swing = MOODS[mood]
    beat = 60 / bpm
    n = int(duration * SR)
    out = np.zeros((n + SR * 3, 2))

    def put(x, t, pan=.5, g=1.0):
        i = int(t * SR)
        m = min(len(x), len(out) - i)
        if i >= 0 and m > 0:
            out[i:i + m] += np.c_[x[:m] * np.cos(pan * np.pi / 2), x[:m] * np.sin(pan * np.pi / 2)] * g * 1.3

    def deg(d, octv=0):
        return root + 12 * (octv + d // 7) + scale[d % 7]

    def level(t):
        return next((v for a, b, v in intensity or [] if a <= t < b), .45)
    motif = [int(v) for v in rng.choice([0, 1, 2, 4, 5, 7], 4)]
    rhythm = [(0, 1), (1, .5), (1.5, .5), (2, 1.5)] if mood == "playful" else [(0, 1.5), (1.5, .5), (2, 2)]
    bars = int(np.ceil(duration / (4 * beat))) + 1
    for b in range(bars):
        t0, ch = b * 4 * beat, prog[b % 8]
        lv = level(t0 + beat)
        for q in range(4):
            tq = t0 + q * beat
            if tq > duration - 1.2 * beat:
                break
            if mood in ("playful", "tense"):
                put(pluck(hz(deg(ch if q % 2 == 0 else ch + 4, -2)), beat * 1.1, .3, rng), tq, .45, .95)
                off = tq + beat * (.5 + swing * .5)
                for k in (0, 2, 4):
                    put(pluck(hz(deg(ch + k, 0)), beat * .5, .7, rng), off + k * .006, .30, .34)
            else:
                if q == 0:
                    for k, p in ((0, .3), (2, .5), (4, .7)):
                        put(pad(hz(deg(ch + k, 0)), 4.3 * beat), tq, p, .8)
                    put(pad(hz(deg(ch, -1)), 4.2 * beat), tq, .5, 1.1)
                put(pluck(hz(deg(ch + (0, 2, 4, 2)[q], 1)), beat * 1.6, .7, rng), tq, .65, .42)
            if lv > .6 or mood == "epic":
                put(drum("kick", rng), tq, .5, .7 if q % 2 == 0 else .35)
                put(drum("snare", rng), tq + beat / 2, .55, .35)
                put(drum("shake", rng), tq + beat / 4, .7, .6)
            if mood == "playful":
                put(drum("shake", rng), tq + beat * .5, .7, .55)
        if b % 4 != 3 or lv > .6:
            for (s, d), m in zip(rhythm, motif if b % 2 == 0 else motif[::-1]):
                ts = t0 + s * beat
                if ts + d * beat > duration - .8:
                    break
                note = deg(ch + (m % 5 if m % 2 == 0 else (m + 1) % 5), 1)
                if mood == "playful":
                    put((reed if b % 8 < 4 else bell)(hz(note), d * beat * .92), ts, .6, .62)
                else:
                    put(bell(hz(note), d * beat * 1.8), ts, .6, .42)
    end = max(0, duration - 1.1 * beat)
    for k in (0, 2, 4, 7):                                    # button ending on the home chord
        put(bell(hz(deg(k, 0)), 1.6), end, .3 + .06 * k, .45)
        put(pluck(hz(deg(k, -1)), 1.4, .6, rng), end, .5, .5)
    # light room
    wet = np.zeros_like(out)
    for d, g in ((.031, .22), (.047, .17), (.071, .13), (.113, .09)):
        k = int(d * SR)
        wet[k:] += out[:-k, ::-1] * g
    x = filt(out + wet, "highpass", 45)[:n]
    f = int(min(.8, duration / 4) * SR)
    x[-f:] *= np.linspace(1, 0, f)[:, None] ** .7
    return limit(x / max(1e-6, np.abs(x).max()) * .8)
