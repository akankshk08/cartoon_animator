"""Automatic sound director and mixer: every effect is triggered by an animation event at its exact time."""
from __future__ import annotations
import zlib
from pathlib import Path
import numpy as np
from . import dsp, music, sfx
from .dsp import SR
from ..engines.sets import AMBIENCE, SURFACE

# gain per event family: cartoon mixes are bold, cinematic mixes are natural and deep
PROFILES = {
    "2d": {"foley": .55, "cartoon": 1.0, "impact": .85, "ambience": .55, "music": .62, "reverb": .06, "comic": True},
    "3d": {"foley": .70, "cartoon": .72, "impact": .95, "ambience": .75, "music": .58, "reverb": .12, "comic": True},
    "cinematic": {"foley": .85, "cartoon": .30, "impact": 1.15, "ambience": 1.0, "music": .66, "reverb": .20, "comic": False}}


def _pan(x, p):
    p = float(np.clip(.5 + p, .08, .92))
    return np.c_[x * np.cos(p * np.pi / 2), x * np.sin(p * np.pi / 2)] * 1.25


class Tracks:
    def __init__(self, total: float):
        self.n = int(total * SR)
        self.t = {k: np.zeros((self.n, 2)) for k in ("dialogue", "vocal", "foley", "cartoon", "ambience", "music")}
        self.cues: list[dict] = []

    def add(self, track, x, t, gain=1.0, pan=0.0, label=""):
        x = x if x.ndim == 2 else _pan(x, pan)
        i = int(round(t * SR))
        if i < 0:
            x, i = x[-i:], 0
        m = min(len(x), self.n - i)
        if m > 0:
            self.t[track][i:i + m] += x[:m] * gain
            self.cues.append({"track": track, "sound": label, "t": round(t, 4), "dur": round(m / SR, 3), "gain": round(gain, 3)})


# what a species sounds like when it roars; everybody else growls or roars by size
VOICE_OF = {"snake": "hiss", "owl": "screech", "parrot": "screech", "penguin": "screech", "bird": "screech", "pig": "squeal", "mouse": "squeal", "rabbit": "squeal"}


def species(chars, c) -> str:
    return chars[c].appearance.species if c in chars else ""


def size_of(chars, c) -> float:
    return float(np.clip(chars[c].appearance.height * chars[c].motion.weight ** .5, .4, 2)) if c in chars else 1.0


def cue_events(tr: Tracks, bake, scene, t0: float, prof: dict, chars, wavs) -> None:
    """Foley and cartoon effects for one scene that starts at t0 on the film timeline."""
    surf = "cave" if scene.location == "cave" else SURFACE[scene.location]
    cam_x = np.mean([a.joints[:, 0, 0] for a in bake.actors.values()], axis=0) if bake.actors else np.zeros(bake.n)
    last_step: dict = {}
    for e in bake.events:
        t, k, s = e["t"], e["kind"], e["strength"]
        rng = np.random.default_rng(zlib.crc32(f"{scene.id}{t}{k}".encode()))
        i = min(bake.n - 1, int(t * bake.fps))
        x = e.get("x")
        if x is None and e.get("who") in bake.actors:
            x = bake.actors[e["who"]].joints[i, 0, 0]
        pan = float(np.clip(((x if x is not None else cam_x[i]) - cam_x[i]) * .09, -.32, .32))
        T, F, C, I = t0 + t, prof["foley"], prof["cartoon"], prof["impact"]
        heavy = float(np.clip(chars[e["who"]].motion.weight * chars[e["who"]].appearance.height, .5, 2)) if e.get("who") in chars else 1
        if k == "footstep":
            if t - last_step.get(e.get("who"), -1) < .07:
                continue
            last_step[e.get("who")] = t
            tr.add("foley", sfx.footstep(rng, surf, heavy, e.get("gait") == "run"), T, F * s * .75, pan, f"footstep {surf}")
        elif k == "bounce":
            tr.add("foley", sfx.bounce(rng, s), T, F * .9, pan, "bounce")
            if prof["comic"] and s > .5:
                tr.add("cartoon", sfx.boing(rng, 250, .35), T, C * .28 * s, pan, "boing")
        elif k == "roll":
            tr.add("foley", sfx.roll(rng, e["dur"], e.get("pace")), T, F * .30, pan, "roll")
        elif k == "drag":
            tr.add("foley", sfx.drag(rng, e["dur"], e.get("pace")), T, F * .7, pan, "drag")
        elif k == "bonk":
            tr.add("cartoon", sfx.bonk(rng), T, max(C, .7) * .85, pan, "bonk")
        elif k == "toss":
            tr.add("foley", sfx.whoosh(rng, .32), T - .06, F * .55, pan, "whoosh")
            if prof["comic"]:
                tr.add("cartoon", sfx.slide_whistle(rng, True, .5), T, C * .20, pan, "slide whistle up")
        elif k in ("catch", "grab"):
            tr.add("foley", sfx.catch(rng), T, F * .8, pan, k)
            if prof["comic"] and k == "grab":
                tr.add("cartoon", sfx.pop(rng), T, C * .40, pan, "pop")
        elif k == "jump":
            tr.add("cartoon" if prof["comic"] else "foley", sfx.boing(rng) if prof["comic"] else sfx.whoosh(rng), T, C * .5, pan, "jump")
        elif k in ("land", "impact"):
            tr.add("foley", sfx.thud(rng, heavy), T, I * (.95 if k == "impact" else .6), pan, "thud")
            if k == "impact":
                tr.add("foley", sfx.rustle(rng, .5), T, F * .8, pan, "rustle")
        elif k == "slip":
            tr.add("foley", sfx.whoosh(rng, .4), T, F * .7, pan, "whoosh")
            if prof["comic"]:
                tr.add("cartoon", sfx.slide_whistle(rng, False, .52), T, C * .34, pan, "slide whistle down")
        elif k == "swish":
            tr.add("foley", sfx.whoosh(rng, .24), T, F * .45 * s, pan, "whoosh")
        elif k == "gasp":
            tr.add("foley", sfx.rustle(rng), T, F * .5, pan, "cloth")
        elif k == "sit":
            tr.add("foley", sfx.thud(rng, .5), T, F * .35, pan, "sit")
        elif k == "roar":
            tr.add("vocal", sfx.roar(rng, size_of(chars, e.get("who")), VOICE_OF.get(species(chars, e.get("who")), "growl" if heavy < 1 else "roar")), T, .95, pan * .6, "roar")
            tr.add("foley", sfx.boom(rng), T + .02, I * .30 * min(1.4, heavy), pan, "roar weight")
        elif k == "flap":
            tr.add("foley", sfx.flap(rng, size_of(chars, e.get("who"))), T, F * .9 * s, pan, "wing")
        elif k == "slither":
            tr.add("foley", sfx.slither(rng), T, F * .75 * s, pan, "slither")
        elif k == "punch":
            tr.add("foley", sfx.punch(rng, prof["comic"]), T, I * .8, pan, "hit")
            if prof["comic"]:
                tr.add("cartoon", sfx.boing(rng, 220, .4), T + .03, C * .25, pan, "boing")
        elif k == "clap":
            tr.add("foley", sfx.clap(rng), T, F * .9, pan, "clap")
        elif k == "crunch":
            tr.add("foley", sfx.crunch(rng), T, F * .8 * s, pan, "bite")
        elif k == "release":
            tr.add("foley", sfx.release(rng, .6 + .6 * s), T, F * .9, pan, "breaks loose")
        elif k == "strain":
            tr.add("foley", sfx.effort(rng, size_of(chars, e.get("who"))), T, F * .6 * s, pan, "strain")
        for w in wavs.get(k, {}).get(e.get("who"), []):
            tr.add("vocal", dsp.read(w), T, .85, pan * .5, k)


def scene_ambience(tr: Tracks, scene, t0, dur, prof):
    kinds = list(AMBIENCE[scene.location])
    if scene.weather == "rain":
        kinds = [k for k in kinds if k != "birds"] + ["rain"]
    if scene.weather == "windy":
        kinds.append("wind")
    if scene.time == "night":
        kinds = ["crickets" if k == "birds" else k for k in kinds]
    rng = np.random.default_rng(zlib.crc32(scene.id.encode()))
    pre = .35 if t0 > .4 else 0                                # overlaps a little into the previous scene
    d = dur + pre + .35
    x = sum(sfx.ambience(k, d, rng) for k in kinds)
    f = int(.5 * SR)
    x[:f] *= np.linspace(0, 1, f)[:, None]
    x[-f:] *= np.linspace(1, 0, f)[:, None]
    tr.add("ambience", x, t0 - pre, prof["ambience"], 0, "+".join(kinds))


def duck(level: np.ndarray, depth_db: float) -> np.ndarray:
    """Gain curve that lowers music while somebody speaks: quick down, slow up, starting just before the line."""
    from scipy.ndimage import maximum_filter1d
    hop = SR // 100
    n = len(level) // hop + 1
    e = np.abs(np.pad(level, ((0, n * hop - len(level)), (0, 0)))).max(axis=1).reshape(n, hop).max(axis=1)
    on = maximum_filter1d((e > .012).astype(float), 35)        # hold through short gaps
    on = np.roll(on, -6)
    g, y = np.zeros(n), 0.0
    for i in range(n):
        y += (on[i] - y) * (.18 if on[i] > y else .035)
        g[i] = y
    return np.interp(np.arange(len(level)), np.arange(n) * hop, dsp.db(-depth_db) ** g)[:, None]


def loudness(x: np.ndarray) -> float:
    """Integrated loudness in LUFS (ITU-R BS.1770, gated)."""
    from scipy import signal
    y = signal.lfilter([1.53512485958697, -2.69169618940638, 1.19839281085285], [1, -1.69065929318241, .73248077421585], x, axis=0)
    y = signal.lfilter([1, -2, 1], [1, -1.99004745483398, .99007225036621], y, axis=0)
    b, h = int(.4 * SR), int(.1 * SR)
    if len(y) < b:
        return -70.0
    c = np.cumsum(np.vstack([np.zeros((1, y.shape[1])), y * y]), axis=0)
    p = ((c[b::h] - c[:-b:h][: len(c[b::h])]) / b).sum(axis=1)
    L = -.691 + 10 * np.log10(np.maximum(p, 1e-12))
    g = p[L > -70]
    if not len(g):
        return -70.0
    g2 = p[(L > -70) & (L > -.691 + 10 * np.log10(g.mean()) - 10)]
    return float(-.691 + 10 * np.log10(g2.mean()))


def mixdown(tr: Tracks, prof: dict, duck_db: float = 11.0, target: float = -16.0) -> tuple[np.ndarray, dict]:
    voice = tr.t["dialogue"] + tr.t["vocal"]
    g = duck(voice, duck_db)
    fx = tr.t["foley"] + tr.t["cartoon"]
    wet = np.zeros_like(fx)
    for d, k in ((.023, .5), (.041, .4), (.067, .3), (.101, .2)):
        s = int(d * SR)
        wet[s:] += (fx[:-s, ::-1] + voice[:-s, ::-1] * .35) * k
    bus = {"dialogue": voice * 1.25, "sfx": fx * .62 * (.6 + .4 * g) + wet * prof["reverb"], "ambience": tr.t["ambience"] * (.55 + .45 * g), "music": tr.t["music"] * prof["music"] * g}
    x = sum(bus.values())
    L = loudness(x)
    for _ in range(3):                                         # limiting changes loudness a little, so converge
        y = dsp.limit(x * dsp.db(target - L), .84)
        L -= target - loudness(y)
    tr.bus, tr.gain = bus, dsp.db(target - L)
    on = np.abs(voice).max(axis=1) > .02
    gap = 20 * np.log10(max(1e-6, dsp.rms((voice * 1.25)[on].ravel())) / max(1e-6, dsp.rms((x - voice * 1.25)[on].ravel()))) if on.any() else None
    return y, {"loudness_lufs": round(loudness(y), 2), "peak_dbfs": round(20 * np.log10(max(1e-9, np.abs(y).max())), 2), "voice_over_bed_db": round(float(gap), 1) if gap is not None else None}


def hush(tr: Tracks, spans: list[tuple[float, float]], level: float = .42, ramp: float = .7) -> None:
    """The music thins out under quiet, tender lines and comes back slowly. The words carry the moment."""
    g, t = np.ones(tr.n), np.arange(tr.n) / SR
    for a, b in spans:
        g = np.minimum(g, 1 - (1 - level) * np.clip((t - a + ramp) / ramp, 0, 1) * np.clip((b + 1.6 * ramp - t) / (1.6 * ramp), 0, 1))
    tr.t["music"] *= g[:, None]


STEMS = ("dialogue", "sfx", "ambience", "music")


def write_stems(tr: Tracks, out: Path) -> None:
    """Four finished stems with the balance and ducking of the film: played together they are the mix before its final limiter. The raw tracks stay beside them."""
    out.mkdir(parents=True, exist_ok=True)
    peak = max(1.0, *(float(np.abs(v).max()) * tr.gain for v in tr.bus.values()))       # one gain for all four keeps the balance
    for k, v in tr.bus.items():
        dsp.write(out / f"stem_{k}.wav", v * tr.gain / peak)
    for k, v in tr.t.items():
        dsp.write(out / f"{k}.wav", np.clip(v, -1, 1))


def score(tr: Tracks, mood: str, total: float, scenes: list[dict], title: str = "") -> None:
    """scenes: {t0, t1, music, tension: [(t0, t1, level)]}. "auto" follows the story; a fixed mood keeps its colour but still follows the tension."""
    if mood == "none" or not scenes:
        return
    parts = [(s["t0"], s["t1"], (s["music"] or "playful") if mood == "auto" else mood) for s in scenes]
    names = " / ".join(dict.fromkeys(p[2] for p in parts))
    tr.add("music", music.film_score(parts, total, zlib.crc32(title.encode()) % 9999, [q for s in scenes for q in s["tension"]]), 0, 1.0, 0, f"original score: {names}")
