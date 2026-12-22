"""Voice acting on top of a neutral reading. The voice is taken apart into melody, throat shape and breath (WORLD vocoder), each is performed, and it is put together again.

Emotion is not just higher and louder: a sad line has a flat, falling melody and air in it, fear trembles, anger is rough and bright, a whisper has no melody at all.
"""
from __future__ import annotations
import zlib
import numpy as np
from . import dsp
from .dsp import SR

STEP = 5.0                                       # milliseconds between analysis frames
# pace, pitch (semitones), melody range, loudness (dB), breath, tremble, sob, giggle, roughness, brightness (dB per octave), last-word rise (semitones)
NEUTRAL = dict(pace=1.0, pitch=0.0, range=1.05, loud=0.0, air=0.0, tremble=0.0, sob=0.0, giggle=0.0, rough=0.0, bright=0.0, rise=0.0)
MOODS = {
    "neutral": {}, "happy": dict(pace=1.03, pitch=.6, range=1.35, loud=.5, bright=.6, rise=.6), "sad": dict(pace=.84, pitch=-1.0, range=.62, loud=-3, air=.30, sob=.25, bright=-1.6, rise=-1.6),
    "angry": dict(pace=1.06, pitch=-.2, range=1.30, loud=3, rough=.55, bright=2.2, rise=-1.2), "afraid": dict(pace=1.12, pitch=1.3, range=.85, loud=-1.5, air=.35, tremble=.9, bright=-.3, rise=.8),
    "surprised": dict(pace=1.02, pitch=1.6, range=1.75, loud=1.5, air=.1, bright=.8, rise=2.4), "sarcastic": dict(pace=.90, pitch=-.7, range=1.15, loud=-.5, bright=-.4, rise=-2.0),
    "confused": dict(pace=.93, pitch=.3, range=1.25, loud=-.5, air=.08, rise=2.6), "excited": dict(pace=1.10, pitch=1.4, range=1.6, loud=2.5, bright=1.4, rise=1.0), "laughing": dict(pace=1.02, pitch=1.2, range=1.4, loud=1, air=.18, giggle=.8, bright=.5, rise=.8)}
DELIVERY = {  # how it is said, on top of the mood
    "": {}, "whisper": dict(pace=.94, loud=-7, air=1.0, bright=.4), "shout": dict(pace=.96, pitch=2.2, range=1.25, loud=5, rough=.25, bright=3.0), "cry": dict(pace=.86, pitch=1.0, air=.3, sob=1.0, tremble=.5, loud=-1.5),
    "laugh": dict(giggle=1.0, air=.2, pitch=.8), "breathless": dict(pace=1.05, air=.45, loud=-2), "growl": dict(pitch=-1.5, rough=1.0, pace=.92, bright=.8)}


def performance(mood: str, delivery: str, amount: float) -> dict:
    """The numbers for one line. amount is the character's own expressiveness: 0 = flat reader, 2 = ham."""
    out = dict(NEUTRAL)
    for part in (MOODS[mood], DELIVERY[delivery]):
        for k, v in part.items():
            out[k] = out[k] * (1 + (v - 1) * amount) if k in ("pace", "range") else out[k] + v * amount
    for k in ("air", "tremble", "sob", "giggle", "rough"):
        out[k] = float(np.clip(out[k], 0, 1.3))
    if delivery == "whisper":                      # a whisper is a whisper, however quiet the character's acting is
        out["air"] = 1.0
    out["pace"], out["range"] = float(np.clip(out["pace"], .7, 1.35)), float(np.clip(out["range"], .2, 2.4))
    return out


def analyse(x: np.ndarray, sr: int = SR):
    import pyworld as pw
    x = np.ascontiguousarray(x, dtype=np.float64)
    f0, t = pw.harvest(x, sr, f0_floor=60, f0_ceil=650, frame_period=STEP)
    f0 = pw.stonemask(x, f0, t, sr)
    return f0, pw.cheaptrick(x, f0, t, sr), pw.d4c(x, f0, t, sr)


def warp(sp: np.ndarray, k: float) -> np.ndarray:
    """Moves the resonances of the throat: k > 1 = a smaller body, k < 1 = a bigger one."""
    n = sp.shape[1]
    src = np.minimum(np.arange(n) / k, n - 1)
    i = src.astype(int)
    f = src - i
    L = np.log(np.maximum(sp, 1e-16))
    return np.exp(L[:, i] * (1 - f) + L[:, np.minimum(i + 1, n - 1)] * f)


def perform(raw: np.ndarray, pitch: float, formant: float, p: dict, energy: float, seed: int = 0) -> np.ndarray:
    """raw: a neutral take at 48 kHz. The result has exactly the same length, so mouth timing stays right."""
    import pyworld as pw
    rng = np.random.default_rng(seed)
    x = dsp.filt(raw, "highpass", 60)
    f0, sp, ap = analyse(x)
    n, t = len(f0), np.arange(len(f0)) * STEP / 1000
    on = f0 > 0
    gain = np.ones(n)
    if on.sum() > 4:
        L = np.interp(np.arange(n), np.flatnonzero(on), np.log2(f0[on]))
        mid = np.median(L[on])
        shape = (L - mid) * p["range"]
        tail = np.clip((t - (t[np.flatnonzero(on)[-1]] - .38)) / .38, 0, 1) ** 1.5        # what the voice does on the last word
        shape = shape + tail * p["rise"] / 12
        wob = _smooth(rng.standard_normal(n), 10)
        shape = shape + p["tremble"] * (.045 * np.sin(2 * np.pi * 6.8 * t + 1.5 * wob) + .02 * wob)
        gain *= 1 - .30 * min(1, p["tremble"]) * (.5 + .5 * np.sin(2 * np.pi * 6.8 * t + 1.5 * wob + 1))
        if p["sob"]:                                                                     # the voice catches, drops and comes back
            c = _pulses(t, 1.7, rng)
            shape, gain = shape - p["sob"] * .16 * c, gain * (1 - .55 * min(1, p["sob"]) * c)
        if p["giggle"]:
            g = .5 + .5 * np.sin(2 * np.pi * 5.4 * t + wob)
            shape, gain = shape + p["giggle"] * .10 * (g - .5), gain * (1 - .42 * min(1, p["giggle"]) * (1 - g))
        shape = np.clip(shape, -.95, 1.05)
        if p["rough"]:                                                                   # every second pulse of the vocal folds is weaker
            shape = shape + p["rough"] * .014 * rng.standard_normal(n)
        f0 = np.where(on, np.clip(2 ** (mid + shape + (pitch + p["pitch"]) / 12), 55, 1100), 0)
    sp = warp(sp, 2 ** (formant / 12)) if abs(formant) > .05 else sp
    hz = np.linspace(0, SR / 2, sp.shape[1])
    tilt = 10 ** (p["bright"] * np.clip(np.log2(np.maximum(hz, 80) / 900), -2, 3.2) / 10)
    sp = np.ascontiguousarray(sp * tilt)
    air = min(1.0, p["air"])
    if air > 0:
        ap = np.clip(ap + (1 - ap) * air * np.clip(.35 + hz / 3500, 0, 1), 1e-6, 1)
    if air >= 1:                                                                         # whisper: no vocal folds, only air
        f0 = f0 * 0
        sp = np.ascontiguousarray(sp * 10 ** (np.clip(np.log2(np.maximum(hz, 80) / 700), -3, 1.5) * 4 / 10))
        ap = np.ones_like(ap)
    y = pw.synthesize(np.ascontiguousarray(f0), np.ascontiguousarray(sp), np.ascontiguousarray(ap), SR, STEP)
    y = np.pad(y, (0, max(0, len(raw) - len(y))))[: len(raw)]
    if p["rough"] and on.any():
        m = np.interp(np.arange(len(y)) / SR, t, np.where(f0 > 0, f0, 110)) / 2
        y = y * (1 + .38 * min(1, p["rough"]) * np.sin(2 * np.pi * np.cumsum(m) / SR))
    y = y * np.interp(np.arange(len(y)) / SR, t, _smooth(gain, 3))
    y = y + .20 * dsp.filt(y, "bandpass", [2500, 6000])                                  # presence
    y = y / max(dsp.rms(y[np.abs(y) > .01 * np.abs(y).max()]) if np.abs(y).max() > 0 else 1, 1e-6) * .13
    drive = 1.1 + .22 * max(0, p["loud"]) * energy / 3
    y = np.tanh(y * drive) / drive
    return dsp.limit(y * dsp.db(np.clip(p["loud"], -9, 6)) * (.7 + .3 * energy), .95)


def breath(kind: str, amount: float, seed: int = 0) -> np.ndarray:
    """A short breath before a line: in, for fear and excitement; a sigh out, for sadness."""
    rng = np.random.default_rng(seed)
    d = .30 if kind == "in" else .42
    t = np.arange(int(d * SR)) / SR
    x = dsp.filt(rng.standard_normal(len(t)), "bandpass", [900, 5200] if kind == "in" else [350, 2600])
    env = (t / d) ** 1.4 * np.minimum(1, (d - t) / .04) if kind == "in" else np.minimum(1, t / .05) * (1 - t / d) ** 1.2
    return x * env * .030 * amount


def lead_in(mood: str, delivery: str, amount: float, seed: int) -> np.ndarray:
    if amount < .5:
        return np.zeros(0)
    if delivery in ("cry", "breathless") or mood in ("afraid", "surprised", "excited"):
        return np.r_[breath("in", min(1.4, amount), seed), np.zeros(int(.03 * SR))]
    if mood == "sad":
        return np.r_[breath("out", min(1.3, amount), seed), np.zeros(int(.10 * SR))]
    return np.zeros(0)


def _smooth(x, k):
    w = np.hanning(2 * k + 3)[1:-1]
    return np.convolve(np.pad(x, k, mode="edge"), w / w.sum(), "valid") if len(x) > 2 * k else x


def _pulses(t, rate, rng):
    """Short catches at uneven moments, 0..1."""
    out, at = np.zeros(len(t)), rng.uniform(.1, .5)
    while at < t[-1]:
        out = np.maximum(out, np.exp(-((t - at) / .055) ** 2))
        at += rng.uniform(.5, 1.5) / rate
    return out


def seed_of(*parts) -> int:
    return zlib.crc32("|".join(map(str, parts)).encode())
