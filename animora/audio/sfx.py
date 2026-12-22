"""Procedural sound effects and ambience. Every sound is synthesised here, so all of it is original."""
from __future__ import annotations
import numpy as np
from .dsp import SR, filt

TAU = 2 * np.pi


def tt(d):
    return np.arange(int(d * SR)) / SR


def decay(t, k):
    return np.exp(-t * k)


def fade(x, a=.004, b=.02):
    n, m = min(len(x), int(a * SR)), min(len(x), int(b * SR))
    x = x.copy()
    x[:n] *= np.linspace(0, 1, n)
    x[-m:] *= np.linspace(1, 0, m)
    return x


def sweep(f):
    return np.sin(TAU * np.cumsum(f) / SR)


def noise(n, rng):
    return rng.standard_normal(n)


def footstep(rng, surface="grass", heavy=1.0, run=False):
    t = tt(.17)
    n = noise(len(t), rng)
    thump = np.sin(TAU * (95 - 22 * heavy) * t * (1 - t * 1.2)) * decay(t, 38 / heavy) * (.55 + .5 * heavy)
    if surface in ("grass", "leaves"):
        crunch = filt(n, "bandpass", [900, 4200 if surface == "grass" else 7000]) * decay(t, 34) * (1 + .7 * (rng.random(len(t)) > .985) * 4)
        x = thump * .7 + crunch * .34
    elif surface == "sand":
        x = thump * .5 + filt(n, "bandpass", [500, 2600]) * np.sin(np.pi * np.minimum(1, t / .15)) * .35
    elif surface == "wood":
        x = thump + (np.sin(TAU * 210 * t) * decay(t, 45) + .5 * np.sin(TAU * 470 * t) * decay(t, 70)) * .6 + filt(n, "highpass", 2500) * decay(t, 130) * .18
    else:
        x = thump * .6 + filt(n, "bandpass", [1400, 6000]) * decay(t, 95) * .6
    return fade(x) * (1.2 if run else .85)


def whoosh(rng, d=.36, hi=2600):
    t = tt(d)
    e = np.sin(np.pi * t / d) ** 2
    n = noise(len(t), rng)
    a, b = filt(n, "bandpass", [300, 900]), filt(n, "bandpass", [900, hi])
    m = np.sin(np.pi * t / d)
    return fade((a * (1 - m) + b * m) * e * .8)


def boing(rng, base=170, d=.75):
    t = tt(d)
    f = base * (1 + .55 * np.exp(-t * 5) * np.sin(TAU * 11 * t) + .5 * t)
    return fade((sweep(f) + .4 * sweep(f * 2.01) + .16 * sweep(f * 3.02)) * decay(t, 4.6) * .6)


def bonk(rng, pitch=1.0):
    """A hollow coconut knock with a small spring after it."""
    t = tt(.5)
    x = sum(a * np.sin(TAU * f * pitch * t) * decay(t, k) for f, a, k in ((410, 1, 26), (655, .7, 34), (1130, .4, 52), (1790, .2, 70)))
    x += filt(noise(len(t), rng), "bandpass", [800, 4000]) * decay(t, 160) * .7
    b = boing(rng, 210, .5)
    return fade(x * .8 + np.pad(b * .32, (int(.05 * SR), 0))[: len(x)])


def slide_whistle(rng, up=False, d=.62):
    t = tt(d)
    u = t / d
    f = 1500 - 1050 * u ** 1.4 if not up else 480 + 1000 * u ** 1.2
    f = f * (1 + .012 * np.sin(TAU * 7 * t))
    return fade((sweep(f) + .12 * sweep(2 * f) + filt(noise(len(t), rng), "bandpass", [1500, 4000]) * .03) * .42, .02, .08)


def thud(rng, heavy=1.0):
    t = tt(.55)
    return fade((np.sin(TAU * (74 - 14 * heavy) * t * (1 - .5 * t)) * decay(t, 9) + filt(noise(len(t), rng), "lowpass", 480) * decay(t, 16) * 1.1
                 + filt(noise(len(t), rng), "bandpass", [1500, 5000]) * decay(t, 12) * .16) * 1.1 * heavy ** .4)


def bounce(rng, strength=1.0):
    t = tt(.2)
    return fade((sweep(230 + 120 * np.exp(-t * 26)) * decay(t, 23) + filt(noise(len(t), rng), "bandpass", [500, 2500]) * decay(t, 70) * .5) * (.3 + .6 * strength))


def catch(rng):
    t = tt(.13)
    return fade(filt(noise(len(t), rng), "bandpass", [350, 2600]) * decay(t, 42) * .8 + np.sin(TAU * 165 * t) * decay(t, 34) * .6)


def pop(rng):
    t = tt(.1)
    return fade(sweep(420 + 900 * t / .1) * decay(t, 32) * .7)


def roll(rng, d=1.5):
    t = tt(d)
    x = filt(noise(len(t), rng), "bandpass", [160, 900]) * (.6 + .4 * np.sin(TAU * np.cumsum(9 * (1 - t / d) + 1) / SR))
    return fade(x * (1 - t / d) ** .7 * .5, .05, .2)


def drag(rng, d=1.5):
    t = tt(d)
    x = filt(noise(len(t), rng), "bandpass", [120, 1400]) * (.65 + .35 * np.sin(TAU * 3.1 * t) ** 2)
    return fade(x * .6, .08, .12)


def rustle(rng, d=.32):
    t = tt(d)
    g = np.interp(t, np.linspace(0, d, 12), rng.random(12))
    return fade(filt(noise(len(t), rng), "highpass", 2200) * g * np.sin(np.pi * t / d) * .30)


def twinkle(rng):
    t = tt(.8)
    x = np.zeros(len(t))
    for i, f in enumerate((1568, 2093, 2637, 3136)):
        s = int(i * .07 * SR)
        q = t[: len(t) - s]
        x[s:] += np.sin(TAU * f * q) * decay(q, 8) * .25
    return fade(x)


def door(rng):
    t = tt(.7)
    creak = sweep(260 + 60 * np.sin(TAU * 3 * t) + 90 * t) * (np.sin(TAU * 34 * t) > .2) * .12 * (t < .45)
    s = int(.48 * SR)
    x = filt(creak, "bandpass", [300, 3000])
    k = thud(rng, .7)[: len(t) - s]
    x[s: s + len(k)] += k * .8
    return fade(x)


def shatter(rng):
    t = tt(1.0)
    x = filt(noise(len(t), rng), "highpass", 3000) * decay(t, 18) * .6
    for _ in range(26):
        s = int(rng.uniform(0, .45) * SR)
        q = t[: len(t) - s]
        x[s:] += np.sin(TAU * rng.uniform(2200, 7600) * q) * decay(q, rng.uniform(18, 45)) * rng.uniform(.04, .16)
    return fade(x)


# ---- ambience beds (stereo) -------------------------------------------------------------------------------
def stereo_noise(n, rng, band, kind="bandpass"):
    return np.c_[filt(noise(n, rng), kind, band), filt(noise(n, rng), kind, band)]


def slow(n, rng, period=2.5, lo=.4, hi=1.0):
    k = max(4, int(n / SR / period) + 3)
    return np.interp(np.arange(n), np.linspace(0, n, k), rng.uniform(lo, hi, k))[:, None]


def ambience(kind: str, d: float, rng) -> np.ndarray:
    n = int(d * SR)
    x = np.zeros((n, 2))
    if kind in ("breeze", "leaves"):
        x = stereo_noise(n, rng, [180, 900]) * slow(n, rng, 3, .25, 1) * .10
        if kind == "leaves":
            x += stereo_noise(n, rng, 3500, "highpass") * slow(n, rng, 1.6, .1, 1) ** 2 * .05
    elif kind == "wind":
        x = stereo_noise(n, rng, [120, 700]) * slow(n, rng, 1.8, .3, 1) * .22
    elif kind in ("water", "waves"):
        x = stereo_noise(n, rng, [250, 2200]) * .035
        if kind == "waves":
            t = np.arange(n) / SR
            x = stereo_noise(n, rng, [150, 3200]) * ((.5 + .5 * np.sin(TAU * t / 6.5)) ** 2)[:, None] * .22 + x * .4
        else:
            for _ in range(int(d * 5)):                       # small lapping bubbles
                s, q = int(rng.uniform(0, max(.1, d - .2)) * SR), tt(.09)
                b = sweep(rng.uniform(350, 800) * (1 + 3 * q)) * np.sin(np.pi * q / .09) * .03
                m = min(len(b), n - s)
                p = rng.random()
                x[s:s + m] += np.c_[b[:m] * p, b[:m] * (1 - p)]
    elif kind == "birds":
        for _ in range(max(1, int(d * .75))):
            s, p = rng.uniform(0, max(.1, d - 1)), rng.uniform(.1, .9)
            f0, reps = rng.uniform(2300, 4300), rng.integers(2, 6)
            for r in range(reps):
                q = tt(rng.uniform(.05, .12))
                b = sweep(f0 * (1 + rng.uniform(-.2, .3) * np.sin(np.pi * q / q[-1]) + .02 * np.sin(TAU * 40 * q))) * np.sin(np.pi * q / q[-1]) ** 2 * rng.uniform(.025, .06)
                i = int((s + r * .15) * SR)
                m = min(len(b), max(0, n - i))
                x[i:i + m] += np.c_[b[:m] * p, b[:m] * (1 - p)]
    elif kind in ("crickets", "frogs"):
        t = np.arange(n) / SR
        if kind == "crickets":
            for f, p, r in ((4300, .3, 2.1), (4750, .7, 2.6)):
                b = np.sin(TAU * f * t) * (np.sin(TAU * 28 * t) > 0) * (np.sin(TAU * r * t) > .3) * .016
                x += np.c_[b * p, b * (1 - p)]
        else:
            for _ in range(max(1, int(d * .35))):
                s, q = int(rng.uniform(0, max(.1, d - .5)) * SR), tt(.32)
                b = np.sin(TAU * 190 * q + 3 * np.sin(TAU * 38 * q)) * (np.sin(TAU * 19 * q) > -.2) * np.sin(np.pi * q / .32) * .035
                m, p = min(len(b), n - s), rng.random()
                x[s:s + m] += np.c_[b[:m] * p, b[:m] * (1 - p)]
    elif kind == "rain":
        x = stereo_noise(n, rng, [900, 9000]) * .09 + stereo_noise(n, rng, [150, 600]) * .05
    elif kind == "city":
        x = stereo_noise(n, rng, [60, 420]) * slow(n, rng, 4, .5, 1) * .12
    elif kind == "crowd":
        for _ in range(12):
            f = rng.uniform(250, 900)
            x += stereo_noise(n, rng, [f, f * 1.5]) * slow(n, rng, .35, 0, 1) ** 2 * .03
    elif kind == "fire":
        x = stereo_noise(n, rng, [80, 500]) * slow(n, rng, .3, .4, 1) * .12
        for _ in range(int(d * 14)):
            s, q = int(rng.uniform(0, max(.1, d - .05)) * SR), tt(.02)
            b = noise(len(q), rng) * decay(q, 260) * rng.uniform(.05, .25)
            m = min(len(b), n - s)
            x[s:s + m] += b[:m, None]
    else:
        x = stereo_noise(n, rng, [60, 300]) * .03
    return x
