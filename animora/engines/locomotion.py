"""Body tracks: where the root, feet and spine go. Feet are planted in world space, so they cannot slide."""
from __future__ import annotations
import math
import numpy as np
from .skeleton import Dims

CAMERA_YAW = -math.pi / 2          # facing the viewer


def wrap(a: float) -> float:
    return (a + math.pi) % (2 * math.pi) - math.pi


def same_side(rel: float, now: float, most: float = 1.3) -> float:
    """How far a head turns towards something at the angle rel. For something behind the back it stays on the side to which it is
    already turned, instead of swinging round the front, and no neck turns further than most."""
    if abs(rel) > 1.9 and rel * now < 0:
        rel -= math.copysign(2 * math.pi, rel)
    return max(-most, min(most, rel))


def cheat(yaw: float, k: float = .42, limit: float = 1.0) -> float:
    """Open the pose toward the audience, as stage actors do. limit = furthest turn away from the viewer."""
    a = wrap(yaw - CAMERA_YAW) * (1 - k)
    return CAMERA_YAW + max(-limit, min(limit, a))


def ss(u):
    u = np.clip(u, 0, 1)
    return u * u * (3 - 2 * u)


class Body:
    """Mutable per-character tracks. Every writer fills forward, so later beats start from the current state."""
    legs = 2
    turn_rate = 7.5                                   # radians per second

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
        self.rear = np.zeros(n)                       # four-legged: how far the front end lifts, radians
        self.reachup = np.zeros(n)                    # 1 = head and neck stretch up, -1 = lowered to the ground
        self.flap = np.zeros(n)
        self.gait = np.zeros(n)                       # stride phase, 0..1 per full cycle
        self.F = range(self.legs)
        self.feet = np.zeros((n, self.legs, 3))
        self.foot_pitch = np.zeros((n, self.legs))
        self.planted = np.ones((n, self.legs), bool)
        for f in self.F:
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
        dur = max(dur, abs(dy) / self.turn_rate)
        m = max(3, int(dur * self.fps))
        for k in range(a, self.n):
            u = min(1, (k - a) / m)
            self.yaw[k] = y0 + dy * ss(u)
        if abs(dy) < .5 or self.sitting[a] > .5:
            return
        pair = ((0, .55), (.45, 1)) if dy > 0 else ((.45, 1), (0, .55))
        for f, (u0, u1) in zip(self.F, pair * 2):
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
            self.planted[k, f] = k == b or (k == a and p0[2] < to[2] + .02)
        self.feet[b:, f], self.foot_pitch[b:, f], self.planted[b:, f] = to, 0, True

    def peel(self, k: int, f: int, pulled: np.ndarray) -> None:
        """A foot at full stretch rolls off the ground, but only just before its next step or while it lands. Any other stretch stays on record as a slide."""
        if self.planted[k, f] and np.linalg.norm(pulled) > .008 * self.d.H and not (self.planted[max(0, k - 1), f] and self.planted[k + 1:k + 2 + round(.17 * self.fps), f].all()):
            self.planted[k, f] = False

    def stand_up(self, t: float, dur: float = .4) -> None:
        a = self.i(t)
        if self.sitting[a] < .5:
            return
        m = int(dur * self.fps)
        for k in range(a, self.n):
            self.sitting[k] = 1 - ss((k - a) / m)
        for f in self.F:
            self._swing(f, a, a + m, self.stance(f, self.root[a], self.yaw[a]), .02)

    def travel(self, t0: float, t1: float, to, gait: str, face: float | None = None, avoid: list = (), prog=None, way=None) -> None:
        """Walk or run to a point, straight or along a given way. Footfalls sit at fixed distances along the path."""
        self.stand_up(t0)
        a, b = self.i(t0), max(self.i(t0) + 2, self.i(t1))
        p0, p1 = self.root[a].copy(), np.array(to, float)
        if way is not None:
            way = np.array(way, float)
            way += np.linspace(1, 0, len(way))[:, None] * (p0 - way[0])      # from where the body really is
            along = np.r_[0, np.cumsum(np.linalg.norm(np.diff(way, axis=0), axis=1))]
        D = float(np.linalg.norm(p1 - p0)) if way is None else float(along[-1])
        if D < .05:
            return
        run = gait == "run"
        direction = math.atan2(p1[1] - p0[1], p1[0] - p0[0])
        go = face if prog else cheat(direction, .10, 2.4)
        end = go if face is None else face
        step = max(.12, self.d.leg or self.d.H * .3) * self.d.stride * (1.75 if run else 1.02) * (.85 + .15 * self.style.exaggeration)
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
        if prog:                                      # hauling: the load decides how fast the body moves
            dist = D * np.asarray(prog((a + np.arange(self.n - a)) / self.fps), float)
        else:
            dist = np.array([D * s_of(min(T, k / self.fps)) for k in range(self.n - a)])
        self.gait[a:] = self.gait[a] + dist / (2 * S)
        flat = max(1e-6, float(np.linalg.norm(p1 - p0)))
        ahead, across = (p1 - p0) / flat, np.array([-(p1 - p0)[1], (p1 - p0)[0]]) / flat
        bends = []                                    # step around anybody standing on the path
        for o, room, deep in avoid if way is None else ():
            rel = np.asarray(o, float) - p0
            s0, l0 = float(rel @ ahead), float(rel @ across)
            if .15 < s0 < D - .15 and abs(l0) < room:
                bends.append((s0, l0 - math.copysign(room, l0 or -1.0), max(room, deep) * 1.15))

        def path(s):
            s = np.atleast_1d(np.asarray(s, float))
            if way is not None:
                return np.c_[np.interp(s, along, way[:, 0]), np.interp(s, along, way[:, 1])]
            side = sum((A * np.exp(-((s - c) / w) ** 2) for c, A, w in bends), np.zeros_like(s))
            side = side * np.array([ss(q / .35) * ss((D - q) / .35) for q in s])
            return p0 + s[:, None] * ahead + side[:, None] * across
        self.root[a:] = path(dist)
        if way is not None and not prog:                # the body faces along the curve, and leans into it
            v = path(np.minimum(along + .12, D)) - path(np.maximum(along - .12, 0))
            turnings = np.unwrap([cheat(math.atan2(q[1], q[0]), .10, 2.4) for q in v])
            heading = lambda s: float(np.interp(s, along, turnings))
            end = heading(D) if face is None else face
        else:
            heading = lambda s: go
        y0, turn_in, turn_out = self.yaw[a], .24, .30
        off = wrap(y0 - heading(0))
        for k in range(a, self.n):
            t = (k - a) / self.fps
            y = heading(dist[k - a]) + off * (1 - ss(t / turn_in))
            self.yaw[k] = y + wrap(end - heading(D)) * ss((t - (T - turn_out)) / turn_out)
        self.moving[a:b] = 2 if run else 1
        lean = (.30 if run else .07) * self.style.exaggeration
        for k in range(a, b):
            t = (k - a) / self.fps
            self.lean[k] += lean * ss(t / .2) * ss((T - t) / .25) - (.16 if run else .05) * math.exp(-((T - t - .06) / .08) ** 2)
        inv = lambda d: a + int(np.searchsorted(dist[: b - a + 1], min(d, D * .9995)))
        self._steps(a, b, D, S, N, path, heading, end, inv, run, gait)

    def _steps(self, a, b, D, S, N, path, go, end, inv, run, gait) -> None:
        width = (1.36 if run else .84) * S
        lift = self.d.leg * (.46 if run else .24)
        contact = [a, a]                              # last frame each foot touched down
        for f in self.F:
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
                y = go(land * S) if land < N else end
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
            for f in self.F:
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
        for f in self.F:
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
            for f in self.F:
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
            for f in self.F:
                qf = min(steps, 2 * math.floor((u + f) / 2) + 2 * ss(((u + f) % 2) - .5) - f) if u < steps else steps
                self.feet[k, f] = feet0[f] + np.array([0, 0, height * max(0, qf) / steps])
                self.planted[k, f] = k > b
        for q in range(steps):
            self.event(t0 + (t1 - t0) * (q + .6) / steps, "footstep", .4, gait="walk")

    def stumble(self, t0: float, t1: float) -> None:
        """Trips, windmills, and recovers without falling."""
        a, b, y = self.i(t0), self.i(t1), self.yaw[self.i(t0)]
        fwd = np.array([math.cos(y), math.sin(y)])
        p0 = self.root[a].copy()
        go = .42 * self.d.H
        for k in range(a, self.n):
            u = min(1, (k - a) / max(1, b - a))
            self.root[k] = p0 + fwd * go * ss(u / .7)
            if k < b:
                self.lean[k] += .55 * math.sin(math.pi * min(1, u / .62)) ** 1.5 - .20 * math.sin(math.pi * max(0, (u - .62) / .38))
                self.drop[k] += .16 * self.d.leg * math.sin(math.pi * u)
        m = max(6, b - a)
        for q, f in enumerate([*self.F, *self.F]):
            u0 = q / (2 * self.legs) * .8
            k0, k1 = a + int(u0 * m), a + int((u0 + .22) * m)
            at = p0 + fwd * go * ss((u0 + .30) / .7)
            self._swing(f, k0, k1, self.stance(f, at, y), .16 * self.d.leg, "run")
            self.event(k1 / self.fps, "footstep", .9 * self.style.weight, gait="run", x=float(at[0]))
        self.event(t0 + .03, "slip", .6)

    def fly(self, t0: float, t1: float, to=None, height: float = .9) -> None:
        """Takes off, travels through the air and lands softly. Only rigs with wings stay up; others make a long leap."""
        self.stand_up(t0)
        a, b = self.i(t0), self.i(t1)
        p0 = self.root[a].copy()
        p1 = np.array(to, float) if to else p0
        if np.linalg.norm(p1 - p0) > .1:
            self.turn(t0, cheat(math.atan2(p1[1] - p0[1], p1[0] - p0[0]), .12, 1.5), .3)
        feet0 = [self.feet[a, f] - np.array([*p0, 0]) for f in self.F]
        for k in range(a, self.n):
            u = min(1, (k - a) / max(1, b - a))
            z = height * ss(u / .22) * ss((1 - u) / .24)
            self.root[k] = p0 + (p1 - p0) * ss((u - .08) / .84)
            self.air[k] = z + (.05 * self.d.H * math.sin((k - a) / self.fps * 2 * math.pi * 2.6) if 0 < u < 1 and z > .1 else 0)
            self.flap[k] = 1.0 if 0 < u < .97 else 0
            for f in self.F:
                self.feet[k, f] = np.array([*self.root[k], 0]) + feet0[f] + np.array([0, 0, self.air[k] + .12 * self.d.leg * min(1, z * 3)])
                self.planted[k, f] = not 0 < u < 1
            if u < 1:
                self.lean[k] += .22 * math.sin(math.pi * u)
        self.squash += [(t0 + .02, .12), (t1 - .04, -.16 * self.style.weight)]
        for q in np.arange(t0, t1 - .15, .19):
            self.event(q, "flap", .7)
        self.event(t1 - .04, "land", .5 * self.style.weight)

    def haul(self, t0: float, t1: float, to, heading: float, prog) -> None:
        self.travel(t0, t1, to, "walk", heading, (), prog)

    def hop(self, t0: float, t1: float, by, height: float = 1.0) -> None:
        """One quick sideways leap, crouched, with a landing."""
        a, T = self.i(t0), t1 - t0
        p0 = self.root[a].copy()
        feet0 = self.feet[a].copy()
        for k in range(a, self.n):
            u = min(1, (k / self.fps - t0) / T)
            q, z = float(ss((u - .18) / .5)), .30 * self.d.leg * height * math.sin(math.pi * float(np.clip((u - .18) / .5, 0, 1)))
            self.root[k] = p0 + np.asarray(by, float) * q
            self.air[k] = z
            self.drop[k] += .45 * self.d.leg * math.sin(math.pi * min(1, u * 1.05)) * (u < .95)
            self.side[k] += -.35 * math.sin(math.pi * u)
            for f in self.F:
                self.feet[k, f] = feet0[f] + np.array([*(np.asarray(by, float) * q), z])
                self.planted[k, f] = not 0 < q < 1
        self.event(t0 + .16 * T, "jump", .5)
        self.event(t0 + .68 * T, "land", .6 * self.style.weight)

    def knock(self, t: float, dx: float) -> None:
        """Pushed back by a blow: momentum carries the body, the feet catch it."""
        a = self.i(t)
        p0, m = self.root[a].copy(), max(4, int(.55 * self.fps))
        for k in range(a, self.n):
            u = min(1, (k - a) / m)
            self.root[k] += np.array([dx * (1 - (1 - u) ** 2), 0]) if k >= a else 0
            if u < 1:
                fwd = math.cos(self.yaw[k])
                self.lean[k] += (.42 if dx * fwd > 0 else -.42) * math.sin(math.pi * u ** .6)
        for q, f in enumerate(self.F):
            self._swing(f, a + 1 + q * m // 6, a + m // 2 + q * m // 5, self.stance(f, (p0[0] + dx, p0[1]), self.yaw[a]), .08 * self.d.leg)
        self.squash.append((t, -.22))

    def shift(self, off: np.ndarray) -> None:
        """Moves the whole track by off (n,2) without making a planted foot slide. Somebody who stands and has to give way takes real side steps."""
        if not np.abs(off).max() > 1e-4:
            return
        t = int(.6 * self.fps)
        if self.n > 3 * t:                                       # the way aside ends before the scene does, or there is no time left for the last step
            u = np.arange(2 * t) / (2 * t)
            off = np.concatenate([off[:-2 * t], np.stack([np.interp(self.n - 2 * t + (u - u * u / 2) * 2 * t, np.arange(self.n), off[:, q]) for q in (0, 1)], axis=1)])
        self.root += off
        n, m, far = self.n, max(4, round(.20 * self.fps)), .16 * (self.d.leg or .3)
        long = np.zeros((n, self.legs), bool)
        keys, vals = [[] for _ in self.F], [[] for _ in self.F]
        for f in self.F:
            on = self.planted[:, f]
            edge = np.flatnonzero(np.diff(np.r_[0, on.astype(int), 0]))
            for s, e in zip(edge[::2], edge[1::2]):
                if e - s > 2 * m and np.ptp(off[s:e], axis=0).max() > .25 * far:
                    long[s:e, f] = True
                else:
                    v = off[(s + e) // 2]
                    keys[f] += [s, e - 1]
                    vals[f] += [v, v]
        held, k, turn = {}, 0, 0
        pairs = ((0, 3), (1, 2)) if self.legs == 4 else tuple((f,) for f in self.F)

        def note(f, q, v):
            keys[f].append(q)
            vals[f].append(v)

        def pass_by(q):                                          # a long stand begins or ends at this frame
            for f in self.F:
                before = q > 0 and long[q - 1, f]
                if long[q, f] and not before:
                    held[f] = off[q].copy()
                    note(f, q, held[f])
                elif before and not long[q, f]:
                    note(f, q - 1, held[f])
        while long.any() and k < n:
            pass_by(k)
            ahead = off[min(n - 1, k + m // 2)]
            gone = {f: float(np.linalg.norm(ahead - held[f])) for f in self.F if long[k, f]}
            ready = [g for g in pairs[turn % len(pairs):] + pairs[:turn % len(pairs)] if any(gone.get(f, 0) > far for f in g)]
            if not ready or k + m >= n:
                k += 1
                continue
            for f in ready[0]:
                if f in gone and long[k:k + m + 1, f].all():
                    note(f, k, held[f])
                    held[f] = off[min(n - 1, k + m + m // 2)].copy()
                    note(f, k + m, held[f])
                    self.feet[k:k + m + 1, f, 2] += .16 * self.d.leg * np.sin(np.pi * np.arange(m + 1) / m)
                    self.planted[k + 1:k + m, f] = False
            self.event((k + m) / self.fps, "footstep", .3 * self.style.weight, gait="walk", x=float(self.root[k, 0]))
            turn += 1
            for q in range(k + 1, k + m):
                pass_by(q)
            k += m
        for f in self.F:
            if keys[f]:
                order = np.argsort(keys[f], kind="stable")
                x, v = np.asarray(keys[f])[order], np.asarray(vals[f])[order]
                for q in (0, 1):
                    self.feet[:, f, q] += np.interp(np.arange(n), x, v[:, q])
