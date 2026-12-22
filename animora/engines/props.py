"""Deterministic rigid-body motion for hand props: gravity, bounces, rolling friction, attachment."""
from __future__ import annotations
import math
import numpy as np

G = 9.81


def bounce_path(p0, target, ground: float, vz0: float, T: float, fps: float, restitution=.55):
    """Leave p0 with vertical speed vz0, bounce on the ground, and roll to rest at target after T seconds.
    Returns positions (n,3), the rolled distance per frame and bounce events (time, strength)."""
    n = max(2, int(T * fps) + 1)
    pos, hits = np.zeros((n, 3)), []
    d = np.array([target[0] - p0[0], target[1] - p0[1]])
    z, v, t = p0[2], vz0, 0.0
    sub = 8
    dt = 1 / (fps * sub)
    for i in range(n):
        u = 1 - (1 - min(1, i / fps / T)) ** 2        # uniform deceleration = rolling friction
        pos[i] = (p0[0] + d[0] * u, p0[1] + d[1] * u, z)
        for _ in range(sub):
            v -= G * dt
            z += v * dt
            t += dt
            if z <= ground:
                z = ground
                if v < -.35:
                    hits.append((t, min(1.0, -v / 4)))
                    v = -v * restitution
                else:
                    v = 0.0
    travelled = np.linalg.norm(d) * (1 - (1 - np.clip(np.arange(n) / fps / T, 0, 1)) ** 2)
    return pos, travelled, hits


def arc(p0, p1, T: float, fps: float):
    """Ballistic flight from p0 to p1 in T seconds."""
    n = max(2, int(round(T * fps)) + 1)
    t = np.minimum(np.arange(n) / fps, T)[:, None]
    p0, p1 = np.asarray(p0, float), np.asarray(p1, float)
    v = (p1 - p0) / T
    v[2] += .5 * G * T
    out = p0 + v * t
    out[:, 2] -= .5 * G * t[:, 0] ** 2
    return out


def apex_time(h: float) -> float:
    return math.sqrt(2 * h / G)
