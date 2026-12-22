"""Body tracks: where the root, feet and spine go. Feet are planted in world space, so they cannot slide."""
from __future__ import annotations
import math
import numpy as np
from .skeleton import Dims

CAMERA_YAW = -math.pi / 2          # facing the viewer


def wrap(a: float) -> float:
    return (a + math.pi) % (2 * math.pi) - math.pi


def cheat(yaw: float, k: float = .42, limit: float = 1.0) -> float:
    """Open the pose toward the audience, as stage actors do. limit = furthest turn away from the viewer."""
    a = wrap(yaw - CAMERA_YAW) * (1 - k)
    return CAMERA_YAW + max(-limit, min(limit, a))


def ss(u):
    u = np.clip(u, 0, 1)
    return u * u * (3 - 2 * u)


class Body:
    """Mutable per-character tracks. Every writer fills forward, so later beats start from the current state."""

    def __init__(self, n: int, fps: float, d: Dims, pos, yaw: float, style):
        self.n, self.fps, self.d, self.style = n, fps, d, style
        self.root = np.tile(np.array(pos, float), (n, 1))
        self.yaw = np.full(n, float(yaw))
        self.air = np.zeros(n)
        self.drop = np.zeros(n)                       # hip drop in metres
        self.lean = np.zeros(n)
        self.side = np.zeros(n)
        self.twist = np.zeros(n)
        self.moving = np.zeros(n)                     # 1 walking, 2 running
        self.lying = np.zeros(n)
        self.sitting = np.zeros(n)
        self.feet = np.zeros((n, 2, 3))
        self.foot_pitch = np.zeros((n, 2))
        self.planted = np.ones((n, 2), bool)
        for f in (0, 1):
            self.feet[:, f] = self.stance(f, pos, yaw)
        self.squash: list[tuple[float, float]] = []   # (time, strength) impulses
        self.events: list[dict] = []

    def i(self, t: float) -> int:
        return int(np.clip(round(t * self.fps), 0, self.n - 1))

    def stance(self, f: int, pos, yaw: float) -> np.ndarray:
        s = 1 if f == 0 else -1                        # 0 = left
        w = self.d.hipw * 1.15 * s
        fwd = .06 * self.d.H * (1 if f == 0 else -.4)
        return np.array([pos[0] + math.cos(yaw) * fwd - math.sin(yaw) * w, pos[1] + math.sin(yaw) * fwd + math.cos(yaw) * w, self.d.foot])

    def event(self, t: float, kind: str, strength: float = 1.0, **kw) -> None:
        self.events.append({"t": round(float(t), 4), "kind": kind, "strength": round(float(strength), 3), **kw})

    def turn(self, t: float, yaw: float, dur: float = .38) -> None:
        a = self.i(t)
        y0 = self.yaw[a]
        dy = wrap(yaw - y0)
        if abs(dy) < .12:
            return
        dur = max(dur, abs(dy) / 7.5)
        m = max(3, int(dur * self.fps))
        for k in range(a, self.n):
            u = min(1, (k - a) / m)
            self.yaw[k] = y0 + dy * ss(u)
        if abs(dy) < .5 or self.sitting[a] > .5:
            return
        for f, (u0, u1) in enumerate(((0, .55), (.45, 1)) if dy > 0 else ((.45, 1), (0, .55))):
            self._swing(f, a + int(u0 * m), a + max(2, int(u1 * m)), self.stance(f, self.root[a], y0 + dy), .10 * self.d.leg)

    def _swing(self, f: int, a: int, b: int, to: np.ndarray, lift: float, gait: str = "") -> None:
        a, b = min(a, self.n - 1), min(b, self.n - 1)
        p0 = self.feet[a, f].copy()
        for k in range(a, b + 1):
            u = (k - a) / max(1, b - a)
            p = p0 + (to - p0) * ss(u)
            p[2] = p0[2] + (to[2] - p0[2]) * u + lift * math.sin(math.pi * u) ** .85
            self.feet[k, f] = p
            self.foot_pitch[k, f] = (-.75 * math.sin(math.pi * min(1, u * 1.8)) if u < .55 else .42 * math.sin(math.pi * (u - .55) / .45)) * (1 if gait else .3)
            self.planted[k, f] = k in (a, b)
        self.feet[b:, f], self.foot_pitch[b:, f], self.planted[b:, f] = to, 0, True

    def stand_up(self, t: float, dur: float = .4) -> None:
        a = self.i(t)
        if self.sitting[a] < .5:
            return
        m = int(dur * self.fps)
        for k in range(a, self.n):
            self.sitting[k] = 1 - ss((k - a) / m)
        for f in (0, 1):
            self._swing(f, a, a + m, self.stance(f, self.root[a], self.yaw[a]), .02)

    def travel(self, t0: float, t1: float, to, gait: str, face: float | None = None, avoid: list = ()) -> None:
        """Walk or run to a point. Footfalls sit at fixed distances along the path."""
        self.stand_up(t0)
        a, b = self.i(t0), max(self.i(t0) + 2, self.i(t1))
        p0, p1 = self.root[a].copy(), np.array(to, float)
        D = float(np.linalg.norm(p1 - p0))
        if D < .05:
            return
        run = gait == "run"
        direction = math.atan2(p1[1] - p0[1], p1[0] - p0[0])
        go = cheat(direction, .10, 2.4)
        end = go if face is None else face
        step = self.d.leg * (1.75 if run else 1.02) * (.85 + .15 * self.style.exaggeration)
        N = max(2, round(D / step))
        S = D / N
        T = (b - a) / self.fps
        acc, dec = min(.28, T * .3), min(.36, T * .3)
        v = 1 / (T - acc / 2 - dec / 2)

        def s_of(t):                                  # trapezoidal speed profile, 0..1
            if t < acc:
                return .5 * v * t * t / acc
            if t < T - dec:
                return v * (t - acc / 2)
            return 1 - .5 * v * max(0, T - t) ** 2 / dec
        dist = np.array([D * s_of(min(T, k / self.fps)) for k in range(self.n - a)])
        ahead, across = (p1 - p0) / D, np.array([-(p1 - p0)[1], (p1 - p0)[0]]) / D
        bends = []                                    # step around anybody standing on the path
        for o, room in avoid:
            rel = np.asarray(o, float) - p0
            s0, l0 = float(rel @ ahead), float(rel @ across)
            if .15 < s0 < D - .15 and abs(l0) < room:
                bends.append((s0, l0 - math.copysign(room, l0 or -1.0), room * 1.25))

        def path(s):
            s = np.atleast_1d(np.asarray(s, float))
            side = sum((A * np.exp(-((s - c) / w) ** 2) for c, A, w in bends), np.zeros_like(s))
            side = side * np.array([ss(q / .35) * ss((D - q) / .35) for q in s])
            return p0 + s[:, None] * ahead + side[:, None] * across
        self.root[a:] = path(dist)
        y0, turn_in, turn_out = self.yaw[a], .24, .30
        for k in range(a, self.n):
            t = (k - a) / self.fps
            y = y0 + wrap(go - y0) * ss(t / turn_in)
            self.yaw[k] = y + wrap(end - go) * ss((t - (T - turn_out)) / turn_out)
        self.moving[a:b] = 2 if run else 1
        lean = (.30 if run else .07) * self.style.exaggeration
        for k in range(a, b):
            t = (k - a) / self.fps
            self.lean[k] += lean * ss(t / .2) * ss((T - t) / .25) - (.16 if run else .05) * math.exp(-((T - t - .06) / .08) ** 2)
        inv = lambda d: a + int(np.searchsorted(dist[: b - a + 1], min(d, D * .9995)))
        width = (1.36 if run else .84) * S
        lift = self.d.leg * (.46 if run else .24)
        contact = [a, a]                              # last frame each foot touched down
        for f in (0, 1):
            j = 1 + f                                 # index of this foot's next footfall
            while j <= N + 1:
                land = min(j, N)
                centre = (j - 1) * S
                lo, hi = max(0.0, centre - width / 2), min(D, centre + width / 2)
                if j > N:
                    lo = max(0.0, D - width * .75)
                k0, k1 = inv(lo), max(inv(lo) + 2, inv(hi) if hi < D else b)
                k0 = max(k0, contact[f])
                k1 = max(k1, k0 + 2)
                y = go if land < N else end
                at = path(land * S)[0]
                target = self.stance(f, at, y) if land == N else np.array([at[0] - math.sin(y) * self.d.hipw * (1 if f == 0 else -1) * .8, at[1] + math.cos(y) * self.d.hipw * (1 if f == 0 else -1) * .8, self.d.foot])
                self._swing(f, k0, min(k1, self.n - 1), target, lift, gait)
                contact[f] = min(k1, self.n - 1)
                self.event(k1 / self.fps, "footstep", (.85 if run else .5) * self.style.weight, gait=gait, x=float(target[0]))
                j += 2

    def jump(self, t0: float, t1: float, to=None) -> None:
        self.stand_up(t0)
        T = t1 - t0
        up, down = t0 + T * .30, t0 + T * .74
        flight = down - up
        h = 9.81 * flight ** 2 / 8 * (.8 + .4 * self.style.exaggeration)
        a, b, c = self.i(up), self.i(down), self.i(t1)
        p0 = self.root[a].copy()
        p1 = np.array(to, float) if to else p0
        feet0 = self.feet[a].copy()
        for k in range(self.i(t0), c + 1):
            t = k / self.fps
            self.drop[k] += self.d.leg * (.42 * math.sin(math.pi * np.clip((t - t0) / (up - t0), 0, 1)) + .38 * math.sin(math.pi * np.clip((t - down) / (t1 - down), 0, 1)))
        for k in range(a, self.n):
            u = np.clip((k / self.fps - up) / flight, 0, 1)
            z = 4 * h * u * (1 - u)
            self.root[k] = p0 + (p1 - p0) * u
            self.air[k] = z if k <= b else self.air[k]
            for f in (0, 1):
                self.feet[k, f] = feet0[f] + np.array([*(p1 - p0) * u, z + .10 * self.d.leg * math.sin(math.pi * u)])
                self.planted[k, f] = not 0 < u < 1
        self.squash += [(up, .16), (down, -.26 * self.style.weight)]
        self.event(up, "jump")
        self.event(down, "land", self.style.weight)

    def sit(self, t0: float, t1: float) -> None:
        a, m = self.i(t0), max(3, self.i(t1) - self.i(t0))
        for k in range(a, self.n):
            self.sitting[k] = ss((k - a) / m)
        y = self.yaw[a]
        for f in (0, 1):
            to = self.stance(f, self.root[a], y) + np.array([math.cos(y), math.sin(y), 0]) * self.d.leg * .85
            self._swing(f, a + m // 4, a + m, to, .04)
        self.event(t1 - .05, "sit", self.style.weight)

    def fall(self, t0: float, t1: float, to=None) -> None:
        """Trip: stumble, dive forward, land on the belly, slide, then get up."""
        self.stand_up(t0)
        a, y, T = self.i(t0), self.yaw[self.i(t0)], t1 - t0
        fwd = np.array([math.cos(y), math.sin(y)])
        p0 = self.root[a].copy()
        p1 = np.array(to, float) if to else p0 + fwd * .55 * self.d.H
        hit, rise = .30 * T, .66 * T
        feet0 = self.feet[a].copy()
        for k in range(a, self.n):
            t = k / self.fps - t0
            self.root[k] = p0 + (p1 - p0) * (1 - (1 - min(1, t / (T * .6))) ** 2)
            down = min(1, t / hit) ** 2 if t < rise else 1 - ss((t - rise) / (T - rise))
            self.lying[k] = down
            hop = .16 * self.d.H * math.sin(math.pi * np.clip(t / hit, 0, 1))
            self.air[k] = hop
            for f in (0, 1):
                s = 1 if f == 0 else -1
                back = np.array([*(self.root[k] - fwd * self.d.leg * 1.05), self.d.foot + .05 * self.d.H + hop])
                back[:2] += np.array([-math.sin(y), math.cos(y)]) * self.d.hipw * s
                stand = feet0[f] if t < rise else self.stance(f, p1, y)
                self.feet[k, f] = stand * (1 - down) + back * down
                self.planted[k, f] = t > T or t <= 0
        self.squash.append((t0 + hit, -.34 * self.style.weight))
        self.event(t0 + .02, "slip")
        self.event(t0 + hit, "impact", 1.2 * self.style.weight)

    def climb(self, t0: float, t1: float, height: float) -> None:
        a, b = self.i(t0), self.i(t1)
        z0 = self.air[a]
        steps = 4
        feet0 = self.feet[a].copy()
        for k in range(a, self.n):
            u = min(1, (k - a) / max(1, b - a)) * steps
            q = min(steps, math.floor(u) + ss((u % 1) * 1.6)) if u < steps else steps
            self.air[k] = z0 + height * q / steps
            for f in (0, 1):
                qf = min(steps, 2 * math.floor((u + f) / 2) + 2 * ss(((u + f) % 2) - .5) - f) if u < steps else steps
                self.feet[k, f] = feet0[f] + np.array([0, 0, height * max(0, qf) / steps])
                self.planted[k, f] = k > b
        for q in range(steps):
            self.event(t0 + (t1 - t0) * (q + .6) / steps, "footstep", .4, gait="walk")
