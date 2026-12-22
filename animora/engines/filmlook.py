"""Finishing of cinematic frames: shutter blur from measured motion, glow, and a grade that follows the mood of the scene."""
from __future__ import annotations
import cv2
import numpy as np

# mood -> (shadow tint, highlight tint, saturation, contrast, brightness)
MOODS = {"happy": ((0, 1, 5), (7, 3, -5), 1.12, 1.05, 1.03), "laughing": ((0, 1, 5), (7, 3, -5), 1.12, 1.05, 1.03), "excited": ((-3, 1, 7), (9, 3, -7), 1.18, 1.10, 1.02),
         "sad": ((-3, 1, 9), (-4, 0, 4), .74, 1.02, .93), "afraid": ((-5, 3, 9), (-4, 3, 1), .80, 1.14, .88), "angry": ((5, -2, -1), (9, -1, -7), 1.02, 1.18, .93),
         "surprised": ((-3, 1, 7), (6, 3, -4), 1.10, 1.08, 1.0), "neutral": ((-3, 2, 6), (6, 2, -5), 1.02, 1.07, .99)}
SHUTTER = .5          # a half-turn shutter: the picture is exposed for half of every frame


def flow(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Movement from picture a to picture b in pixels, measured at half size."""
    g = [cv2.cvtColor(cv2.resize(x, None, fx=.5, fy=.5, interpolation=cv2.INTER_AREA), cv2.COLOR_RGB2GRAY) for x in (a, b)]
    f = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_FAST).calc(g[0], g[1], None)
    return cv2.resize(cv2.GaussianBlur(f, (0, 0), 2), (a.shape[1], a.shape[0])) * 2


def shutter(prev: np.ndarray | None, now: np.ndarray, after: np.ndarray | None, steps: int = 9) -> np.ndarray:
    """Smears every pixel along its own path while the shutter is open. Still parts of the picture stay perfectly sharp."""
    H, W = now.shape[:2]
    fs = [f for f in (flow(now, after) if after is not None else None, -flow(now, prev) if prev is not None else None) if f is not None]
    if not fs:
        return now
    v = np.mean(fs, axis=0) * SHUTTER
    size = np.linalg.norm(v, axis=2)
    if np.quantile(size, .995) < .8:
        return now
    v *= np.minimum(1, H * .06 / np.maximum(size, 1e-6))[..., None]                     # a wrong measurement may not tear the picture apart
    gx, gy = np.meshgrid(np.arange(W, dtype=np.float32), np.arange(H, dtype=np.float32))
    out = np.zeros(now.shape, np.float32)
    for t in np.linspace(-.5, .5, steps):
        out += cv2.remap(now, gx + (v[..., 0] * t).astype(np.float32), gy + (v[..., 1] * t).astype(np.float32), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    m = np.clip(size - .5, 0, 1)[..., None]
    return (out / steps * m + now * (1 - m)).astype(np.uint8)


def bloom(rgb: np.ndarray, k: float = .55) -> np.ndarray:
    """Soft glow around bright areas."""
    small = cv2.resize(rgb, None, fx=.25, fy=.25, interpolation=cv2.INTER_AREA).astype(np.float32)
    glow = cv2.GaussianBlur(np.maximum(small - 170, 0) * 1.4, (0, 0), small.shape[0] / 28)
    glow = cv2.resize(glow, (rgb.shape[1], rgb.shape[0]), interpolation=cv2.INTER_LINEAR)
    x = rgb.astype(np.float32)
    return (255 - (255 - x) * (1 - np.clip(glow, 0, 255) / 255 * k)).clip(0, 255).astype(np.uint8)


def grade(rgb: np.ndarray, mood: str) -> np.ndarray:
    dark, light, sat, con, gain = MOODS.get(mood, MOODS["neutral"])
    x = rgb.astype(np.float32) * gain
    y = x @ np.array([.2126, .7152, .0722], np.float32)
    x = y[..., None] + (x - y[..., None]) * sat
    x = (x - 112) * con + 112
    u = np.clip(y / 255, 0, 1)[..., None]
    return (x + np.array(dark, np.float32) * (1 - u) ** 2 + np.array(light, np.float32) * u ** 2).clip(0, 255).astype(np.uint8)


def finish(mood: str):
    """The function that edit.encode_frames calls for every cinematic frame: (previous, this, next) -> finished picture."""
    return lambda prev, now, after: grade(bloom(shutter(prev, now, after)), mood)
