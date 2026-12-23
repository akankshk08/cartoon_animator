"""What hands do besides being somewhere: open before they take hold, close round the thing, lie flat against a load, open again to let go.
Weights per frame, shared by every renderer; the drawing blends finished poses, so nothing pops."""
from __future__ import annotations
import numpy as np
from .face import smooth
from .locomotion import ss

POSES = ("open", "support", "grip", "press")                     # what is left over is the relaxed hand; drawn by figure2d.hand


def hands(reach: list[dict], n: int, fps: float) -> tuple[np.ndarray, np.ndarray]:
    """(n, 2, 4) weights of the poses for the left and right hand, and (n, 2, 3) the middle of what the hand is busy with."""
    w, at = np.zeros((n, 2, 4)), np.zeros((n, 2, 3))
    for r in reach:
        k0, k1 = max(0, r["k0"]), min(n, r["k1"])
        if k1 <= k0:
            continue
        k = np.arange(k0, k1)
        into, out = max(r["in"], .12 * fps if k0 > 0 else 0), max(r["out"], .10 * fps if k1 < n and not r.get("on") else 0)
        if "attach" in r:                                        # down to it with an open hand, then up with a closed one
            into = max(1, r["attach"] - k0)
        a = ss((k - k0) / into) if into else np.ones(len(k))
        z = ss((k1 - k) / out) if out else np.ones(len(k))
        closed = ss((a - .72) / .28) * ss((z - .55) / .45)
        near = np.minimum(1, 2.2 * np.minimum(a, z))
        for h in (0, 1) if "only" not in r else (r["only"],):
            busy = np.array([not any(p <= q < e for p, e in r.get("free", ())) or h for q in k], float)
            c, o = closed * busy, near * (1 - closed) * busy
            pose = 3 if r.get("haul") == "push" else 2
            if "pts" in r and not r.get("haul"):                 # round somebody's back: the fingers lie on it, half closed
                c = c * .6
            new = np.zeros((len(k), 4))
            new[:, 0], new[:, pose] = o, c
            better = new.sum(axis=1) > w[k, h].sum(axis=1)
            w[k[better], h] = new[better]
            mid = r["pts"][k].mean(axis=1) if "pts" in r else r["pos"][k]
            at[k[better], h] = mid[better]
    return smooth(w.reshape(n, 8), fps * .03).reshape(n, 2, 4), at


def support(w: np.ndarray, wrists: np.ndarray, at: np.ndarray, r: float) -> np.ndarray:
    """A thing that lies above the hand is carried on an open palm, not gripped."""
    under = np.clip((at[:, :, 2] - wrists[:, :, 2]) / max(r, 1e-6) - .7, 0, 1)
    w[:, :, 1], w[:, :, 2] = w[:, :, 2] * under, w[:, :, 2] * (1 - under)
    return w
