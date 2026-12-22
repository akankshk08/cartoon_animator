"""A small generative composer: original themes, played by synthesised instruments, fitted to scene length and mood."""
from __future__ import annotations
import numpy as np
from .dsp import SR, filt, limit

TAU = 2 * np.pi
MAJOR, MINOR, LYDIAN, HARMONIC = (0, 2, 4, 5, 7, 9, 11), (0, 2, 3, 5, 7, 8, 10), (0, 2, 4, 6, 7, 9, 11), (0, 2, 3, 5, 7, 8, 11)
# bpm, root (MIDI), scale, chord roots by scale degree, swing, instruments: bass, chords, lead, second lead; drums
MOODS = {
    "playful": (126, 60, MAJOR, (0, 5, 3, 4, 0, 3, 1, 4), .16, "pizz", "uke", "reed", "bell", "light"),
    "gentle": (84, 57, MAJOR, (0, 4, 5, 3, 0, 2, 3, 4), .0, "low", "strings", "harp", "flute", ""),
    "tense": (112, 57, HARMONIC, (0, 0, 5, 4, 0, 3, 5, 4), .0, "pulse", "tremolo", "low_reed", "bell", "pulse"),
    "epic": (100, 50, MINOR, (0, 5, 2, 6, 0, 5, 3, 4), .0, "low", "strings", "brass", "strings_hi", "big"),
    "wonder": (76, 62, LYDIAN, (0, 1, 0, 4, 5, 1, 3, 4), .0, "low", "strings", "bell", "flute", ""),
    "sad": (66, 57, MINOR, (0, 5, 3, 4, 0, 2, 3, 4), .0, "low", "strings", "flute", "harp", ""),
    "triumph": (120, 60, MAJOR, (0, 3, 4, 0, 5, 3, 4, 4), .0, "low", "strings", "brass", "bell", "big")}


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


def strings(f, d, soft=.35):
    """A section of players: slightly detuned saws that swell in, with a bow's vibrato."""
    t = np.arange(int(d * SR)) / SR
    x = np.zeros(len(t))
    for k, dt in enumerate((-.0045, -.0018, .0013, .0041)):
        ph = f * (1 + dt) * t + .0032 * f / 6 * np.sin(TAU * (5.1 + .2 * k) * t + k)
        x += 2 * ((ph + k * .23) % 1) - 1
    x = filt(x, "lowpass", min(9000, 1500 + 3.2 * f))
    return x * np.minimum(1, t / soft) * np.minimum(1, (d - t) / .30).clip(0) * .085


def tremolo(f, d):
    t = np.arange(int(d * SR)) / SR
    return strings(f, d, .12) * (.55 + .45 * np.sin(TAU * 11 * t))


def brass(f, d):
    t = np.arange(int(d * SR)) / SR
    e = np.minimum(1, t / .07) * (.75 + .25 * np.exp(-t * 3)) * np.minimum(1, (d - t) / .10).clip(0)
    x = sum(np.sin(TAU * h * f * t + .02 * h * np.sin(TAU * 5 * t)) * np.exp(-h * .34 / (.35 + e)) for h in range(1, 12))
    return np.tanh(x * .8) * e * .30


def flute(f, d, rng):
    t = np.arange(int(d * SR)) / SR
    ph = TAU * f * t + .0045 * f / 5 * TAU * np.sin(TAU * 5 * t) / TAU * np.minimum(1, t / .4)
    air = filt(rng.standard_normal(len(t)), "bandpass", [max(200, f * .9), min(16000, f * 2.6)]) * .05
    return (np.sin(ph) + .22 * np.sin(2 * ph) + .06 * np.sin(3 * ph) + air) * np.minimum(1, t / .07) * np.minimum(1, (d - t) / .10).clip(0) * .26


def timpani(f=62):
    t = np.arange(int(1.1 * SR)) / SR
    return (np.sin(TAU * f * t) + .5 * np.sin(TAU * f * 1.5 * t) * np.exp(-t * 4) + .3 * np.sin(TAU * f * 2 * t) * np.exp(-t * 6)) * np.exp(-t * 3.6) * .8


def swell(rng, d=1.6):
    """A cymbal roll that leads into the next passage."""
    t = np.arange(int(d * SR)) / SR
    return filt(rng.standard_normal(len(t)), "highpass", 3800) * (t / d) ** 2.6 * np.minimum(1, (d - t) / .05) * .22


def play(name: str, f: float, d: float, rng) -> np.ndarray:
    return {"uke": lambda: pluck(f, d, .7, rng), "pizz": lambda: pluck(f, d, .3, rng) * 1.6, "harp": lambda: pluck(f, d * 1.6, .7, rng), "reed": lambda: reed(f, d), "low_reed": lambda: reed(f / 2, d) * 1.1, "bell": lambda: bell(f, d * 1.5),
            "strings": lambda: strings(f, d), "strings_hi": lambda: strings(f, d, .15) * 1.5, "tremolo": lambda: tremolo(f, d), "brass": lambda: brass(f, d), "flute": lambda: flute(f, d, rng), "low": lambda: strings(f, d, .25) * 1.5, "pulse": lambda: pluck(f, d, .3, rng) * 1.5}[name]()


def theme(seed: int) -> list[tuple[int, float]]:
    """The film's own melody: eight notes (scale step, beats). Every mood plays the same theme in its own scale and colours."""
    rng = np.random.default_rng(seed)
    first = [0, int(rng.choice([2, 4])), int(rng.choice([4, 5, 7])), int(rng.choice([2, 3, 4]))]
    answer = [first[1], first[2], int(rng.choice([1, 2, 6])), 0]
    r = [(1, .5, .5, 2), (1.5, .5, 1, 1), (.5, .5, 1, 2)][int(rng.integers(3))]
    return list(zip(first + answer, r + r))


def compose(mood: str, duration: float, seed: int = 1, intensity=None, tune=None, ending: bool = True) -> np.ndarray:
    """Stereo music for `duration` seconds. intensity: (t0, t1, level 0..1). Layers enter and leave with it: bass and chords, melody, counter-melody, drums."""
    rng = np.random.default_rng(seed)
    bpm, root, scale, prog, swing, bass, chords, lead, second, drums = MOODS[mood]
    bpm *= 1 + float(np.clip(np.mean([v for *_, v in intensity]) - .45, -.2, .3)) * .12 if intensity else 1
    beat, n = 60 / bpm, int(duration * SR)
    out, tune = np.zeros((n + SR * 4, 2)), tune or theme(seed)

    def put(x, t, pan=.5, g=1.0):
        i = int(t * SR)
        m = min(len(x), len(out) - i)
        if i >= 0 and m > 0:
            out[i:i + m] += np.c_[x[:m] * np.cos(pan * np.pi / 2), x[:m] * np.sin(pan * np.pi / 2)] * g * 1.3

    def deg(d, octv=0):
        return root + 12 * (octv + d // 7) + scale[d % 7]

    def level(t):
        return next((v for a, b, v in intensity or [] if a <= t < b), .45)
    stop, long = duration - (1.2 * beat if ending else .1), chords in ("strings", "tremolo")
    for b in range(int(np.ceil(duration / (4 * beat))) + 1):
        t0, ch = b * 4 * beat, prog[b % 8]
        if t0 > stop:
            break
        lv = max(level(t0 + beat), level(t0 + 3 * beat))
        left = min(4.1 * beat, duration + .5 - t0)
        if long:
            for k, p in ((0, .28), (2, .5), (4, .72)):
                put(play(chords, hz(deg(ch + k, 0)), left, rng), t0, p, .55 + .5 * lv)
            put(play(bass if bass != "pulse" else "low", hz(deg(ch, -1)), left, rng), t0, .5, .6 + .4 * lv)
        for q in range(4):
            tq = t0 + q * beat
            if tq > stop:
                break
            if not long:
                put(play(bass, hz(deg(ch if q % 2 == 0 else ch + 4, -2)), beat * 1.1, rng), tq, .45, .95)
                for k in (0, 2, 4):
                    put(play(chords, hz(deg(ch + k, 0)), beat * .5, rng), tq + beat * (.5 + swing * .5) + k * .006, .30, .34)
            elif bass == "pulse":
                for e in (0, .5):
                    put(pluck(hz(deg(ch, -2)), beat * .5, .3, rng), tq + e * beat, .5, .75 + .5 * lv)
            elif second == "harp" or lead == "harp" or mood == "wonder":
                put(pluck(hz(deg(ch + (0, 2, 4, 7)[q], 1)), beat * 1.6, .7, rng), tq, .66, .34)
            if drums == "light":
                put(drum("shake", rng), tq + beat * .5, .7, .55)
            if drums == "big" and lv > .4 or lv > .62 and drums:
                if drums == "big" and q in (0, 2):
                    put(timpani(hz(deg(ch, -2)) if q == 0 else 62), tq, .45, .35 + .45 * lv)
                put(drum("kick", rng), tq, .5, (.7 if q % 2 == 0 else .35) * lv * 1.3)
                put(drum("snare", rng), tq + (beat / 2 if drums == "light" else 0), .55, .30 if drums == "light" or q % 2 else 0)
                for e in (.25, .75) if lv > .7 else (.25,):
                    put(drum("shake", rng), tq + beat * e, .7, .6)
        if b % 4 == 3 and lv < .5:
            continue                                                                    # the melody breathes every fourth bar
        ts = t0
        for step, d in (tune[:4] if b % 2 == 0 else tune[4:]):
            if ts + d * beat * .8 > stop:
                break
            note = ch + step if step % 2 == 0 or b % 4 < 2 else step + ch % 2
            who = lead if b % 8 < 4 or lv > .7 else second
            put(play(who, hz(deg(note, 1 if who not in ("brass",) else 0)), d * beat * .94, rng), ts, .60, .55 + .25 * lv)
            if lv > .75 and drums:
                put(play(second, hz(deg(note + 2, 1)), d * beat * .9, rng), ts, .38, .30)
            ts += d * beat
        if level(t0 + 5 * beat) - lv > .2:
            put(swell(rng, 2 * beat), t0 + 2 * beat, .5, 1)
    if ending:                                                                          # button on the home chord
        end = max(0, duration - 1.1 * beat)
        for k in (0, 2, 4, 7):
            put(bell(hz(deg(k, 0)), 1.6), end, .3 + .06 * k, .45)
            put(play("harp" if long else "uke", hz(deg(k, -1)), 1.4, rng), end, .5, .5)
        if drums == "big":
            put(timpani(), end, .5, .8)
    wet = np.zeros_like(out)                                                            # room: larger for the orchestral moods
    for d, g in ((.031, .22), (.047, .17), (.071, .13), (.113, .09)) + (((.173, .10), (.251, .08), (.367, .06), (.521, .04)) if long else ()):
        k = int(d * SR)
        wet[k:] += out[:-k, ::-1] * g
    x = filt(out + wet, "highpass", 40)[:n]
    if ending:
        f = int(min(.8, duration / 4) * SR)
        x[-f:] *= np.linspace(1, 0, f)[:, None] ** .7
    return limit(x / max(1e-6, np.quantile(np.abs(x), .9995)) * .8)


def film_score(parts: list[tuple[float, float, str]], total: float, seed: int, intensity) -> np.ndarray:
    """One score for the whole film. Every part has its own mood; all of them share one theme, and they cross-fade at the scene changes."""
    out, tune, X = np.zeros((int(total * SR) + 1, 2)), theme(seed), .7
    merged: list[list] = []
    for a, b, m in parts:
        if merged and merged[-1][2] == m:
            merged[-1][1] = b
        else:
            merged.append([a, b, m])
    for i, (a, b, m) in enumerate(merged):
        a0, last = max(0, a - X / 2), i == len(merged) - 1
        d = (total if last else b + X / 2) - a0
        x = compose(m, d, seed + i, [(max(0, p - a0), q - a0, v) for p, q, v in intensity if q > a0], tune, last)
        if m in ("tense", "sad", "gentle", "wonder"):
            x = x * .82
        f = min(len(x) // 2, int(X * SR))
        if i:
            x[:f] *= np.sin(np.linspace(0, np.pi / 2, f))[:, None]
        if not last:
            x[-f:] *= np.cos(np.linspace(0, np.pi / 2, f))[:, None]
        k = int(a0 * SR)
        e = min(len(x), len(out) - k)
        out[k:k + e] += x[:e]
    return out[: int(total * SR)]
