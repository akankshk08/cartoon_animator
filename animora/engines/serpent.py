"""Snakes: the whole body follows the head along one path, so no part of the belly ever slides sideways."""
from __future__ import annotations
import math
import numpy as np
from .face import smooth
from .locomotion import Body, cheat, ss, wrap
from .quadruped import PITCH_UP, _mouth_goal, frame_of
from .skeleton import J, JOINTS, unit

POINTS = 34


class SnakeBody(Body):
    legs = 2                       # kept for the shared code; a snake has no feet, so they never carry weight

    def stance(self, f, pos, yaw):
        return np.array([pos[0], pos[1], self.d.girth])

    def __init__(self, n, *a, **k):
        super().__init__(n, *a, **k)
        self.dragged = np.zeros((n, 2))                          # how far the whole body has been hauled backwards

    def haul(self, t0, t1, to, heading, prog):
        a, r0 = self.i(t0), self.root[self.i(t0)].copy()
        super().haul(t0, t1, to, heading, prog)
        if np.cos(heading) * (to[0] - r0[0]) + np.sin(heading) * (to[1] - r0[1]) < 0:
            self.dragged[a:] += self.root[a:] - r0

    def _steps(self, a, b, D, S, N, path, go, end, inv, run, gait):
        self.feet[a:, 0, :2] = self.feet[a:, 1, :2] = self.root[a:]
        self.lean[a:b] *= .4
        for q in np.arange(a / self.fps + .1, b / self.fps - .05, .30 if run else .42):
            self.event(q, "slither", .8 if run else .5, x=float(self.root[self.i(q), 0]))


def spine_path(body, d, n):
    """Arc length travelled per frame, and a function from arc length to a place on the ground (negative = behind the start)."""
    r = body.root - body.dragged
    step = np.linalg.norm(np.diff(r, axis=0), axis=1)
    s = np.r_[0, np.cumsum(step)]
    keep = np.r_[True, step > 1e-5]
    S, R = s[keep], r[keep]
    f0, l0 = (np.array(v[:2]) for v in frame_of(body.yaw[0]))
    side = 1 if l0[0] * (body.cid % 2 * 2 - 1) > 0 else -1
    # before the first frame the body lies in an easy curve behind the head
    back = np.linspace(d.length * 1.6, .02, 60)
    bend = np.array([-f0 * q * .60 + l0 * side * (.55 * q) + np.array([0, .10 * q]) for q in back])
    S = np.r_[-back, S]
    R = np.vstack([r[0] + bend, R])
    lam, amp = d.length * .36, d.length * .050

    def at(q):
        q = np.asarray(q, float)
        p = np.c_[np.interp(q, S, R[:, 0]), np.interp(q, S, R[:, 1])]
        e = np.c_[np.interp(q + .04, S, R[:, 0]), np.interp(q + .04, S, R[:, 1])] - np.c_[np.interp(q - .04, S, R[:, 0]), np.interp(q - .04, S, R[:, 1])]
        e /= np.maximum(np.linalg.norm(e, axis=1), 1e-6)[:, None]
        return p + np.c_[-e[:, 1], e[:, 0]] * (amp * np.sin(2 * math.pi * q / lam))[:, None]
    return s, at


def pose(ch, body, act, reach, hand, n, fps):
    d, t = body.d, np.arange(n) / fps
    joints = np.zeros((n, len(JOINTS), 3))
    head, err, spine = np.zeros((n, 3)), np.zeros(n), np.zeros((n, POINTS, 3))
    s, at = spine_path(body, d, n)
    moving = smooth((body.moving > 0).astype(float)[:, None], fps * .12)[:, 0]
    fast = smooth((body.moving == 2).astype(float)[:, None], fps * .12)[:, 0]
    up_part = d.H * 1.05                                          # length of the raised front
    na = 12
    for k in range(n):
        y, L = body.yaw[k], body.lying[k]
        fwd, left = frame_of(y)
        lift = (1 - .30 * moving[k] - .22 * fast[k]) * (1 - .85 * L) * (1 - body.sitting[k] * .45) * act["squash"][k]
        lift = max(.18, lift - act["drop"][k] / d.H * 1.3 + .22 * max(0, act["reachup"][k]))
        ground = at(s[k] - np.linspace(up_part * .30, d.length - up_part * .7, POINTS - na)) + body.dragged[k]
        root = np.array([*ground[0], d.girth * 1.0 + body.air[k]])
        sway = left * (act["side"][k] * .8 + .07 * math.sin(t[k] * 1.7)) * d.H * .4 * (1 - moving[k])
        hz = max(d.head * .8, (d.H - d.head) * lift) + body.air[k]
        c = np.array([*body.root[k], 0]) + fwd * d.H * (.10 + .55 * act["lean"][k] + .35 * moving[k] + .30 * fast[k]) + sway + PITCH_UP * hz
        hp, hy, hr = act["pitch"][k], act["yaw"][k], act["roll"][k]
        goal, w, size = _mouth_goal(reach, k)
        if goal is not None:
            flat = unit(np.array([*(goal - root)[:2], 0]), tuple(fwd))
            want = goal - unit(flat - PITCH_UP * .12) * (d.mouth + size * .6)
            v = want - root
            want = root + v * min(1, up_part * 1.1 / max(1e-6, np.linalg.norm(v)))
            c = c * (1 - w) + want * w
            dirn = unit(goal - c + flat * d.mouth * 2)
            hp = hp * (1 - w) - math.asin(np.clip(dirn[2], -1, 1)) * w
            hy = hy * (1 - w) + wrap(math.atan2(dirn[1], dirn[0]) - y) * w
        c[2] = max(c[2], d.head * .72)
        face = np.array([math.cos(y + hy), math.sin(y + hy), 0])
        nape = c - face * d.head * .75 - PITCH_UP * d.head * .15
        # a smooth S from the ground up to the nape
        wide = max(0.0, min(1.0, (nape[2] - root[2]) / (up_part * .5)))      # the taller it stands, the broader the curve: forward at the foot, well back under the head
        b1 = root + unit(np.array([*(ground[0] - ground[2]), 0]), tuple(fwd)) * up_part * (.42 + .26 * wide) + PITCH_UP * up_part * .06 * wide
        b2 = nape - face * up_part * (.10 + .16 * wide) - PITCH_UP * max(.05, (nape[2] - root[2])) * .55 - fwd * up_part * (.16 + .26 * wide)
        u = np.linspace(1, 0, na)[:, None]
        rise = (1 - u) ** 3 * root + 3 * u * (1 - u) ** 2 * b1 + 3 * u ** 2 * (1 - u) * b2 + u ** 3 * nape
        rise[:, 2] = np.maximum(rise[:, 2], d.girth)
        spine[k, :na] = rise
        spine[k, na:, :2], spine[k, na:, 2] = ground, d.girth * np.linspace(1, .35, POINTS - na) + body.air[k]
        tipw = max(act["paw_w"][k], .7 * act["wag"][k])            # the tail tip does what hands would do
        if tipw > .01:
            q = np.clip((np.arange(POINTS) - (POINTS - 9)) / 8, 0, 1)
            spine[k, :, 2] += q ** 1.6 * d.H * .55 * tipw
            spine[k, :, 0] += q ** 2 * d.H * .16 * tipw * math.sin(t[k] * 13)
        head[k] = (y + hy, hp, hr)
        jt = joints[k]
        jt[J["hips"]], jt[J["chest"]], jt[J["neck"]], jt[J["head"]] = root, rise[na // 2], nape, c
        for nm in "lr":
            for q in ("sho", "elb", "hand"):
                jt[J[f"{nm}_{q}"]] = rise[na // 2]
            for q in ("hip", "knee", "foot"):
                jt[J[f"{nm}_{q}"]] = root
    return joints, head, err, {"spine": spine}


__all__ = ["SnakeBody", "pose", "cheat"]
