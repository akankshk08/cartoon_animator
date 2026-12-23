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
    elif surface == "snow":                                   # a squeak of packed crystals
        x = thump * .35 + filt(n, "bandpass", [1100, 3800]) * np.sin(np.pi * np.minimum(1, t / .16)) * (.6 + .4 * np.sin(TAU * 62 * t)) * .42
    elif surface == "cave":                                   # stone, with the room answering
        x = thump * .7 + filt(n, "bandpass", [1200, 5200]) * decay(t, 80) * .5
        x = np.pad(x, (0, int(.35 * SR)))
        for d, g in ((.09, .30), (.17, .18), (.27, .10)):
            k = int(d * SR)
            x[k:k + len(t)] += x[:len(t)] * g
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


def pace_of(t, d, pace):
    """Speed over time, 0..1: measured on the object when it is known, else slowing down evenly."""
    return np.interp(t, np.linspace(0, d, len(pace)), pace) if pace and len(pace) > 2 else 1 - t / d


def roll(rng, d=1.5, pace=None):
    t = tt(d)
    v = pace_of(t, d, pace)
    x = filt(noise(len(t), rng), "bandpass", [160, 900]) * (.6 + .4 * np.sin(TAU * np.cumsum(9 * v + 1) / SR))
    return fade(x * v ** .7 * .5, .05, .2)


def release(rng, heavy=1.0):
    """The short knock of something heavy that comes loose."""
    t = tt(.22)
    return fade((np.sin(TAU * np.cumsum(120 * np.exp(-t * 9) + 45) / SR) * decay(t, 16) + filt(noise(len(t), rng), "bandpass", [300, 1800]) * decay(t, 38) * .5) * .6 * heavy, .002, .05)


def drag(rng, d=1.5, pace=None):
    t = tt(d)
    x = filt(noise(len(t), rng), "bandpass", [120, 1400]) * (.65 + .35 * np.sin(TAU * 3.1 * t) ** 2)
    return fade(x * .6 * (pace_of(t, d, pace) ** .6 if pace else 1), .08, .12)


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


def roar(rng, size=1.0, kind="roar", d=1.35):
    """An animal voice made of a rough source and moving throat resonances. size 1 = a lion, below = smaller and higher."""
    t = tt(d)
    base = {"roar": 82, "hiss": 0, "screech": 620, "growl": 64, "squeal": 480}[kind] / max(.45, size) ** .55
    env = np.minimum(1, t / .045) ** .7 * (1 - .22 * np.clip((t - .05) / .18, 0, 1)) * np.where(t < .5 * d, 1, np.exp(-(t - .5 * d) / (.16 * d)))      # bites at once, settles, then dies away
    if kind == "hiss":
        return fade(filt(noise(len(t), rng), "highpass", 3200) * env * (.8 + .2 * np.sin(TAU * 17 * t)) * .22, .02, .1)
    u = t / d
    f = base * (1 + .55 * np.sin(np.pi * np.minimum(1, u * 1.25)) - .25 * u) * (1 + .03 * np.interp(t, np.linspace(0, d, 40), rng.standard_normal(40)))
    ph = TAU * np.cumsum(f) / SR
    src = sum(np.sin(h * ph + rng.random() * 6) / h ** .8 for h in range(1, 18)) * (1 + .7 * np.sin(ph / 2)) + noise(len(t), rng) * (1.1 if kind != "screech" else .5)
    lo, hi = (430, 1500) if kind != "screech" else (1400, 3600)
    k = 1 / max(.5, size) ** .35
    x = 1.0 * filt(src, "bandpass", [lo * .55 * k, lo * 1.6 * k]) + .55 * filt(src, "bandpass", [hi * .7 * k, hi * 1.5 * k]) + .8 * filt(src, "lowpass", 220 * k)
    return fade(np.tanh(x * env * .55) * .9, .01, .12)


def flap(rng, size=1.0):
    d = .20 + .10 * size
    t = tt(d)
    return fade(filt(noise(len(t), rng), "bandpass", [90, 900 / size ** .5]) * np.sin(np.pi * t / d) ** 3 * 1.1, .02, .05)


def slither(rng, d=.4):
    t = tt(d)
    g = np.interp(t, np.linspace(0, d, 26), rng.uniform(.2, 1, 26))
    return fade(filt(noise(len(t), rng), "bandpass", [1600, 7000]) * g * np.sin(np.pi * t / d) * .30, .05, .08)


def punch(rng, comic=True):
    t = tt(.3)
    x = np.sin(TAU * (150 * t - 160 * t * t)) * decay(t, 22) + filt(noise(len(t), rng), "bandpass", [400, 3200]) * decay(t, 55) * 1.1
    return fade(x * (.62 if comic else .5))


def clap(rng):
    t = tt(.16)
    return fade(filt(noise(len(t), rng), "bandpass", [900, 5200]) * (decay(t, 60) + .6 * decay(np.abs(t - .012), 90)) * .9)


def crunch(rng):
    t = tt(.26)
    g = (rng.random(len(t)) > .996).astype(float)
    x = np.convolve(g * rng.uniform(.4, 1, len(t)), np.exp(-np.arange(int(.012 * SR)) / (.0025 * SR)), "same") * noise(len(t), rng)
    return fade(filt(x, "bandpass", [600, 6500]) * decay(t, 7) * .42 + filt(noise(len(t), rng), "bandpass", [500, 2500]) * decay(t, 26) * .4)


def effort(rng, size=1.0, d=.5):
    """The creak of a load that does not want to move."""
    t = tt(d)
    f = 95 / max(.6, size) * (1 + .12 * np.interp(t, np.linspace(0, d, 9), rng.standard_normal(9)))
    return fade(filt(np.sign(sweep(f)) * .5 + noise(len(t), rng) * .25, "bandpass", [180, 1400]) * np.sin(np.pi * t / d) * .35, .05, .1)


def splash(rng, strength=1.0):
    t = tt(.8)
    return fade((filt(noise(len(t), rng), "bandpass", [500, 6000]) * decay(t, 7) + filt(noise(len(t), rng), "lowpass", 400) * decay(t, 12)) * .7 * strength)


def riser(rng, d=1.4):
    """Tension before something happens."""
    t = tt(d)
    return fade((filt(noise(len(t), rng), "bandpass", [300, 1800]) * .4 + sweep(120 + 260 * (t / d) ** 2) * .25) * (t / d) ** 2, .05, .03)


def boom(rng, d=1.8):
    t = tt(d)
    return fade((np.sin(TAU * (48 * t - 4 * t * t)) * decay(t, 2.6) + filt(noise(len(t), rng), "lowpass", 160) * decay(t, 4)) * .9)


def sparkle(rng, d=1.0):
    t = tt(d)
    x = np.zeros(len(t))
    for _ in range(14):
        s = int(rng.uniform(0, .6 * d) * SR)
        q = t[: len(t) - s]
        x[s:] += np.sin(TAU * rng.choice([1760, 2093, 2637, 3136, 3520, 4186]) * q) * decay(q, 10) * .10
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
    elif kind == "cave":
        x = stereo_noise(n, rng, [50, 220]) * slow(n, rng, 5, .5, 1) * .10
        for _ in range(max(1, int(d * .6))):                  # drops that fall into still water, far away
            s, q = int(rng.uniform(0, max(.1, d - 1.2)) * SR), tt(.9)
            b = sweep(rng.uniform(900, 1700) * (1 + .5 * np.exp(-q * 60))) * decay(q, 26) * .05
            for e, g in ((0, 1), (.13, .4), (.29, .22), (.5, .1)):
                i = s + int(e * SR)
                m, p = max(0, min(len(b), n - i)), rng.uniform(.2, .8)
                x[i:i + m] += np.c_[b[:m] * p, b[:m] * (1 - p)] * g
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
