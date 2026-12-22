"""A skirt as cloth: it hangs from the waist in a shape of its own, a leg pushes only the part it touches, and what was
pushed swings back a little later. Worked out once for the whole scene, so both renderers show the same garment."""
from __future__ import annotations
import math
import numpy as np
from .skeleton import J, Dims, unit

AROUND = 16                       # points round the hem
ROWS = (.34, .67, 1.0)            # how far down each ring hangs: hip, thigh, hem
REST = (1.16, 1.36, 1.62)         # their resting radius in girths
CAP = 1.62                        # a leg can push a ring this far beyond its rest; after that the hem rides up
FREQ, DAMP = 1.9, .55             # how slowly it settles


def crossing(leg: np.ndarray, top: np.ndarray, down: np.ndarray, depth: float) -> np.ndarray | None:
    """Where a leg (hip, knee, foot) passes the height of a ring."""
    s = (leg - top) @ down
    for a, b in ((0, 1), (1, 2)):
        if min(s[a], s[b]) <= depth <= max(s[a], s[b]) and abs(s[b] - s[a]) > 1e-6:
            return leg[a] + (leg[b] - leg[a]) * (depth - s[a]) / (s[b] - s[a])
    k = int(np.argmax(s))
    return leg[k] if s[k] > depth * .72 else None


def skirt(ch, joints: np.ndarray, yaw: np.ndarray, squash: np.ndarray, fps: float) -> np.ndarray:
    """(n, rings, points, 3). The first ring sits on the hips, the last one is the hem."""
    d, n = Dims(ch), len(joints)
    L = max(.62 * d.leg, .22 * d.H)
    th = np.linspace(0, 2 * math.pi, AROUND, endpoint=False)
    out = np.zeros((n, len(ROWS), AROUND, 3))
    rest = np.outer(np.array(REST) * d.girth, np.ones(AROUND))
    legs = [joints[:, [J[f"{s}_hip"], J[f"{s}_knee"], J[f"{s}_foot"]]] for s in "lr"]
    r, v, hang, hv = rest.copy(), np.zeros_like(rest), None, np.zeros(3)
    w, sub = 2 * math.pi * FREQ, 3
    dt = 1 / (fps * sub)
    for k in range(-int(.6 * fps), n):                          # it has already come to rest when the scene starts
        i = max(0, k)
        hips = joints[i, J["hips"]]
        spine = unit(joints[i, J["neck"]] - hips)
        thigh = unit(sum(unit(g[i, 1] - g[i, 0]) for g in legs), (0, 0, -1))
        want = unit(-spine * .30 + thigh * .45 + np.array([0, 0, -.55]))
        goal = hips + want * L
        hang = goal.copy() if hang is None else hang
        fwd = np.array([math.cos(yaw[i]), math.sin(yaw[i]), 0])
        need = np.zeros_like(rest)
        lift = np.zeros_like(rest)
        for _ in range(sub):
            hv += (w * w * (goal - hang) - 2 * DAMP * w * hv) * dt
            hang = hang + hv * dt
        lag = hang - goal
        far = float(np.linalg.norm(lag))
        if far > .22 * L:                                       # bounded: cloth trails, it does not fly away
            hang, hv = goal + lag * (.22 * L / far), hv * .6
        down = unit(hang - hips)
        front = unit(fwd - down * float(fwd @ down), (1, 0, 0))
        side = np.cross(down, front)
        for q, u in enumerate(ROWS):
            for g in legs:
                p = crossing(g[i], hips, down, u * L)
                if p is None:
                    continue
                flat = p - hips - down * float((p - hips) @ down)
                x, y = float(flat @ front), float(flat @ side)
                reach = math.hypot(x, y) + d.limb * 1.5
                near = np.clip(np.cos(th - math.atan2(y, x)), 0, 1) ** 1.5
                need[q] = np.maximum(need[q], reach * near)
        roof = rest * CAP
        lift = np.maximum(0, need - roof) * .5
        need = np.minimum(need, roof)
        for _ in range(sub):
            v += (w * w * (rest - r) * .8 - 2 * DAMP * w * v) * dt
            r = r + v * dt
        push = need > r
        v = np.where(push, np.maximum(v, 0) * .3, v)
        r = np.where(push, r + (need - r) * .75, r)
        r = r * .80 + .10 * (np.roll(r, 1, axis=1) + np.roll(r, -1, axis=1))      # neighbouring cloth comes along
        r = np.clip(r, rest * .80, roof)
        if k < 0:
            continue
        for q, u in enumerate(ROWS):
            c = hips + down * u * L * math.sqrt(float(squash[i]))
            out[i, q] = c + np.outer(np.cos(th) * r[q] * (.80 + .14 * u), front) + np.outer(np.sin(th) * r[q], side) - np.outer(lift[q], down)
    out[..., 2] = np.maximum(out[..., 2], .015)
    return out


def hem(cloth: np.ndarray) -> dict[str, np.ndarray]:
    """What the hem does, for checks and measurements: mean radius per frame, and the largest change of any point's distance from the middle (turning round is no change of shape)."""
    ring = cloth[:, -1]
    mid = ring.mean(axis=1, keepdims=True)
    rel = ring - mid
    return {"radius": (far := np.linalg.norm(rel, axis=2)).mean(axis=1), "step": np.r_[0, np.abs(np.diff(far, axis=0)).max(axis=1)]}
