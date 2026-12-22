"""Expressions and mouth shapes, as numbers that both renderers can draw."""
from __future__ import annotations
import numpy as np

# brow_h, brow_tilt (+ angry, - worried), lid (1 open), pupil, smile (-1..1), cheek
EXPR = {
    "neutral":   (0.00, 0.00, 0.92, 1.00, 0.18, 0.0),
    "happy":     (0.30, -.10, 0.88, 1.05, 0.90, 0.7),
    "sad":       (0.05, -.75, 0.66, 1.05, -.75, 0.0),
    "angry":     (-.45, 0.95, 0.72, 0.78, -.60, 0.0),
    "afraid":    (0.65, -.80, 1.18, 0.62, -.45, 0.0),
    "surprised": (0.95, -.15, 1.25, 0.72, 0.05, 0.0),
    "sarcastic": (0.05, 0.25, 0.52, 0.95, 0.35, 0.0),
    "confused":  (0.25, -.35, 0.86, 0.90, -.20, 0.0),
    "excited":   (0.75, -.10, 1.15, 1.18, 1.00, 0.8),
    "laughing":  (0.45, -.15, 0.22, 1.00, 1.00, 1.0),
}
ASYM = {"sarcastic": .55, "confused": .65}     # one brow higher than the other
FACE_KEYS = ["brow_h", "brow_tilt", "lid", "pupil", "smile", "cheek", "asym", "gaze_x", "gaze_y",
             "m_open", "m_width", "m_round", "m_teeth", "m_tongue"]
FI = {k: i for i, k in enumerate(FACE_KEYS)}

# Rhubarb / Hanna-Barbera shapes -> open, width, round, teeth, tongue
VISEMES = {
    "X": (0.00, 1.00, 0.0, 0.0, 0.0), "A": (0.00, 0.92, 0.0, 0.0, 0.0), "B": (0.16, 1.08, 0.0, 1.0, 0.0),
    "C": (0.46, 1.02, 0.0, 0.5, 0.4), "D": (0.90, 1.08, 0.0, 0.5, 0.7), "E": (0.52, 0.76, 0.5, 0.2, 0.3),
    "F": (0.26, 0.42, 1.0, 0.0, 0.0), "G": (0.12, 0.92, 0.0, 1.0, 0.0), "H": (0.48, 0.92, 0.0, 0.3, 1.0),
}


def smooth(x: np.ndarray, sigma: float) -> np.ndarray:
    """Gaussian smoothing along time (frames); keeps the ends in place."""
    if sigma <= 0 or len(x) < 3:
        return x
    r = int(np.ceil(sigma * 3))
    k = np.exp(-.5 * (np.arange(-r, r + 1) / sigma) ** 2)
    k /= k.sum()
    pad = [(r, r)] + [(0, 0)] * (x.ndim - 1)
    return np.apply_along_axis(lambda c: np.convolve(c, k, "valid"), 0, np.pad(x, pad, mode="edge"))


def face_tracks(n: int, fps: float, emotions: list, cues: list, energy: np.ndarray, seed: int, holds: list) -> np.ndarray:
    """emotions: (t0, t1, name); cues: (t0, t1, viseme); holds: (t0, t1, viseme) for gasps, laughs and grunts."""
    f = np.zeros((n, len(FACE_KEYS)))
    base = np.tile(np.array(EXPR["neutral"]), (n, 1))
    asym = np.zeros(n)
    for t0, t1, name in emotions:
        a, b = int(t0 * fps), min(n, int(np.ceil(t1 * fps)))
        base[a:b] = EXPR[name]
        asym[a:b] = ASYM.get(name, 0)
    f[:, 0:6] = smooth(base, fps * .07)
    f[:, FI["asym"]] = smooth(asym[:, None], fps * .07)[:, 0]
    mouth = np.tile(np.array(VISEMES["X"]), (n, 1))
    for t0, t1, v in [*cues, *holds]:
        # mouths lead the sound by one frame, as animators do
        a, b = max(0, int(round(t0 * fps)) - 1), min(n, max(int(round(t0 * fps)), int(round(t1 * fps)) - 1))
        mouth[a:b] = VISEMES[v]
    mouth[:, 0] *= .72 + .5 * np.clip(energy, 0, 1)
    f[:, FI["m_open"]:FI["m_open"] + 5] = smooth(mouth, fps * .022)
    # closed consonants must really close after smoothing
    for t0, t1, v in cues:
        if v == "A":
            i = min(n - 1, int(round((t0 + t1) / 2 * fps)) - 1)
            f[max(0, i), FI["m_open"]] = 0
    blink(f, n, fps, seed)
    return f


def blink(f: np.ndarray, n: int, fps: float, seed: int) -> None:
    rng = np.random.default_rng(seed)
    t = rng.uniform(.6, 2.0)
    shape = [.55, .08, .0, .35, .75]
    while t * fps < n - 6:
        i = int(t * fps)
        for k, v in enumerate(shape):
            f[i + k, FI["lid"]] = min(f[i + k, FI["lid"]], v)
        t += rng.uniform(1.8, 4.2) if rng.random() > .15 else .3
