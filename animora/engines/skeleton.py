"""Joint layout, proportions and two-bone IK. World axes: x right, y away from camera, z up."""
from __future__ import annotations
import numpy as np
from ..schemas import Character
from .rigs import spec

# The sixteen core joints exist for every rig, so camera, sound and quality checks work on all of them.
# Four-legged animals: "arms" are the front legs. Snakes: limbs collapse onto the body. Rig-specific joints are in Actor.extra.
JOINTS = ["hips", "chest", "neck", "head", "l_sho", "l_elb", "l_hand", "r_sho", "r_elb", "r_hand",
          "l_hip", "l_knee", "l_foot", "r_hip", "r_knee", "r_foot"]
J = {n: i for i, n in enumerate(JOINTS)}


class Dims:
    def __init__(self, c: Character):
        a, s = c.appearance, spec(c)
        H = a.height
        self.spec, self.family = s, s.family
        self.H, self.head = H, a.head * H
        self.girth, self.limb = a.girth * H, a.limb * H
        self.foot = self.limb * 1.15                              # ankle height above the ground
        self.leg = a.legs * H                                     # hip joint to ankle, standing
        self.hip = self.leg + self.foot
        self.neck = s.neck * H
        self.lean = s.lean
        self.length = (a.length or s.length) * H                  # animals: hips to shoulders, or a snake's whole body
        up = (H - self.hip - 1.78 * self.head - self.neck * (1 - s.neck_fwd * .5)) / max(.35, np.cos(s.lean))
        self.torso = max(.12 * H, up)                             # hips to neck
        self.arm = s.arm * H if s.arm else max(.30 * H, self.torso * 1.05 + .06 * H)
        self.hipw = self.girth * (.52 if s.family != "quad" else .62)
        self.show = self.girth * s.shoulder
        self.mouth = self.head * SNOUT_REACH.get(a.snout, 1.0)    # head centre to the lips
        self.hands = s.hands
        self.half = self.length / 2 if s.family == "quad" else 0.0
        self.space = max(self.half + self.head, self.girth * 1.1) if s.family == "quad" else max(self.girth, self.head)      # room it needs on the ground
        self.stride = s.stride
        self.muzzle = TRUNK if a.species == "elephant" else [((self.mouth / self.head * .8, 0, -.25), .30)] if self.mouth > 1.6 * self.head else []      # what sticks out of the face
        if self.muzzle is TRUNK:
            self.space += self.head * .9


SNOUT_REACH = {"button": 1.05, "short": 1.30, "long": 1.75, "pig": 1.45, "jaw": 1.95, "serpent": 1.45, "beak": 1.65, "human": 1.02}


LOG, LOG_TURN = 2.2, .42         # half the length of a log in radii, and how far it lies off the straight line across its way, so that its length shows
TRUNK = [((1.25, 0, -.30), .38), ((1.50, 0, -1.0), .30), ((1.45, 0, -1.75), .26), ((1.75, 0, -2.05), .22)]      # centres and radii, in head sizes


def unit(v, fallback=(0, 0, 1)):
    n = np.linalg.norm(v)
    return v / n if n > 1e-9 else np.asarray(fallback, float)


def ik(root, goal, l1, l2, pole, stretch=1.12):
    """Two-bone IK. Returns (mid, end). The limb may stretch slightly, as rubber-hose limbs do."""
    d = goal - root
    dist = np.linalg.norm(d)
    top = (l1 + l2) * stretch
    dirn = unit(d, (0, 0, -1))
    if dist > top:
        goal, dist = root + dirn * top, top
    if dist >= l1 + l2 - 1e-6:
        return (root + goal) / 2, goal
    dist = max(dist, abs(l1 - l2) + 1e-4, 1e-4)
    a = (l1 * l1 - l2 * l2 + dist * dist) / (2 * dist)
    h = np.sqrt(max(0.0, l1 * l1 - a * a))
    side = pole - dirn * np.dot(pole, dirn)
    return root + dirn * a + unit(side, (0, 1, 0)) * h, goal


def chain(base: np.ndarray, aim: np.ndarray, length: float, m: int, fps: float, stiff: float = 9.0, damp: float = .55, droop=0.0, floor: float | None = None) -> np.ndarray:
    """A tail, ear or crest as m linked segments that trail behind their root: overlapping action from simulated physics.
    base (n,3); aim (n,m,3) unit rest directions per segment. Returns (n, m+1, 3)."""
    n, seg = len(base), length / m
    out = np.zeros((n, m + 1, 3))

    def rest(k):
        p = [base[k]]
        for j in range(m):
            p.append(p[-1] + aim[k, j] * seg)
        return np.array(p)
    x = rest(0)
    v = np.zeros_like(x)
    sub, dt = 4, 1 / (fps * 4)
    w = stiff * np.linspace(1.5, .7, m + 1)[:, None]              # the root follows tightly, the tip lags
    for k in range(n):
        goal = rest(k)
        for _ in range(sub):
            v += (w * w * (goal - x) - 2 * damp * w * v) * dt
            v[:, 2] -= droop * dt
            x = x + v * dt
            x[0] = goal[0]
            for j in range(m):                                    # keep every link its own length
                d = x[j + 1] - x[j]
                x[j + 1] = x[j] + d * (seg / max(1e-9, np.linalg.norm(d)))
            if floor is not None:
                x[:, 2] = np.maximum(x[:, 2], floor)
        out[k] = x
    return out
