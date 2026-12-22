"""Skeleton proportions, two-bone IK and joint layout. World axes: x right, y away from camera, z up."""
from __future__ import annotations
import numpy as np
from ..schemas import Character

JOINTS = ["hips", "chest", "neck", "head", "l_sho", "l_elb", "l_hand", "r_sho", "r_elb", "r_hand",
          "l_hip", "l_knee", "l_foot", "r_hip", "r_knee", "r_foot"]
J = {n: i for i, n in enumerate(JOINTS)}


class Dims:
    def __init__(self, c: Character):
        a = c.appearance
        H = a.height
        self.H, self.head = H, a.head * H
        self.girth, self.limb = a.girth * H, a.limb * H
        self.foot = self.limb * 1.15                              # ankle height above the ground
        self.leg = a.legs * H                                     # hip joint to ankle, standing
        self.hip = self.leg + self.foot
        self.torso = max(.12 * H, H - self.hip - 1.78 * self.head)   # hips to neck
        self.arm = max(.30 * H, self.torso * 1.05 + .06 * H)
        self.hipw = self.girth * .52
        self.show = self.girth * .80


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
