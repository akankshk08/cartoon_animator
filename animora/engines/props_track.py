"""Plays every object through the scene. Objects obey one rule: they move only while held, hit, pushed, pulled or falling."""
from __future__ import annotations
import math
import numpy as np
from . import props as P
from .locomotion import ss
from .schedule import DUR, HANDOVER
from .physics import STYLES, bend, coast, effort, flight, mass, side_of, slant
from .skeleton import J, LOG


def carry_point(body, k: int, size: float) -> np.ndarray:
    """Where a held object rests. Objects held in the mouth are fixed to the real mouth later, by attach_mouths()."""
    d, y = body.d, body.yaw[k]
    L, S = body.lying[k], body.sitting[k]
    bob = 0.0
    if body.moving[k]:
        bob = max(0, min(body.feet[k, 0, 2], body.feet[k, 1, 2]) - d.foot) * .8
    if d.hands == "mouth":
        z = d.H - d.head * 1.3 + body.air[k] - body.drop[k]
        fwd = {"quad": d.half + d.neck * d.spec.neck_fwd + d.mouth, "snake": d.H * .15 + d.mouth}.get(d.family, d.torso * math.sin(d.lean) + d.mouth) + size * .6
    else:
        if d.lean > .5:
            z = d.hip + d.torso * .86 * math.cos(d.lean) - d.arm * .35 + body.air[k] - body.drop[k]
            fwd = d.torso * .86 * math.sin(d.lean) + d.arm * .55 + size * .4
        else:
            z = d.foot + d.leg + d.torso * .52 + body.air[k] - body.drop[k] + .10 * d.torso * math.sin(k * .02)
            fwd = d.girth * .95 + size * .9
        z -= (d.leg * .75 if S > .5 else 0)
        fwd += body.lean[k] * d.torso * .6
    if L > 0:
        z = z * (1 - L) + (size + .01) * L
        fwd = fwd * (1 - L) + d.H * .95 * L
    return np.array([body.root[k, 0] + math.cos(y) * fwd, body.root[k, 1] + math.sin(y) * fwd, max(size, z + bob)])


class Track:
    """One object's path. k is the first frame not decided yet."""

    def __init__(self, p, bodies, n, fps, ev, reach, style):
        self.p, self.bodies, self.n, self.fps, self.ev, self.reach, self.st = p, bodies, n, fps, ev, reach, style
        self.pos, self.roll, self.free = np.zeros((n, 3)), np.zeros(n), np.zeros(n, bool)
        self.axis, self.held, self.gone = np.zeros(n), np.full(n, "", dtype="U48"), np.zeros(n)
        self.by = np.full(n, "", dtype="U240")                # who works on it from the audience's side, so that their hands and faces are drawn over it
        self.holder = p.held_by if p.held_by in bodies else None
        self.rest = np.array([*(p.at or (0, 0)), p.size], float)
        self.k = self.grip = 0

    def f(self, t):
        return int(np.clip(round(t * self.fps), 0, self.n))

    def carry(self, a, b, who=None, dz=None):
        who = who or self.holder
        for q in range(a, b):
            self.pos[q] = carry_point(self.bodies[who], q, self.p.size) + (dz(q) if dz is not None else 0)
            self.held[q] = who

    def fill(self, k1):
        k1 = max(self.k, min(self.n, k1))
        if self.holder:
            self.carry(self.k, k1)
        else:
            self.pos[self.k:k1] = self.rest
        self.k = k1

    def hold(self, who, k0, k1, into=0, out=0, **kw):
        if k1 > k0:
            self.reach[who].append({"k0": max(0, k0), "k1": min(self.n, k1), "in": into, "out": out, "pos": self.pos, "size": self.p.size, "prop": self.p.id, **kw})

    def let_go(self, t, soft=.14):
        if self.holder:
            self.hold(self.holder, self.grip, self.f(t), 0, int(soft * self.fps) if soft else 0, carry=True)

    def loose(self, t, start, target, vz, T):
        """Leaves the hands: falls, bounces, rolls or slides to rest."""
        p, fps, k0 = self.p, self.fps, self.f(t)
        path, dist, hits = P.bounce_path(start, target, p.size, vz, T, fps, self.st.bounce * min(1.0, 1.1 / (1 + .03 * mass(p))))
        m = min(self.n - k0, len(path))
        self.pos[k0:k0 + m] = path[:m]
        self.roll[k0:] = self.roll[max(0, k0 - 1)]
        self.roll[k0:k0 + m] += dist[:m] / p.size
        self.roll[k0 + m:] = self.roll[k0 + m - 1]
        self.axis[k0:] = math.atan2(target[1] - start[1], target[0] - start[0])
        self.free[k0:k0 + m] = True
        heavy = mass(p) > 12
        for ht, hs in hits:
            if ht > .05:
                self.ev(t + ht, "impact" if heavy and hs > .5 else "bounce", hs, prop=p.kind, x=float(start[0] + (target[0] - start[0]) * min(1, ht / T)))
        self.ev(t + .05, "roll", .5, prop=p.kind, dur=round(T, 2))
        self.k, self.holder = k0 + m, None
        self.rest = np.array([*path[min(m, len(path)) - 1][:2], p.size])

    # ---- verbs --------------------------------------------------------------------------------------------
    def grab(self, x, who):
        body, r, fps = self.bodies[who], self.p.size, self.fps
        if self.holder:                                      # snatched from somebody
            self.let_go(x.t0 + (x.t1 - x.t0) * .5, 0)
        k0, k_end = self.f(x.t0), self.f(x.t1)
        ka = self.f(x.t0 + (x.t1 - x.t0) * .55)
        self.fill(ka)
        rest = self.pos[max(0, ka - 1)].copy()
        d = body.d
        depth = max(0, d.foot + d.leg + d.torso * .3 - rest[2])
        lean, drop = .75 * min(1, depth / (.4 * d.H)), min(depth * .55, d.leg * .62)
        if d.hands == "hands":
            need = bend(d, float(np.linalg.norm(rest[:2] - body.root[min(self.n - 1, ka)])), rest[2])
            lean, drop = max(lean, need[0]) if depth > 0 else need[0], max(drop, need[1])
        for q in range(k0, k_end):                           # crouch and lean toward it, then rise
            u = (q / fps - x.t0) / (x.t1 - x.t0)
            w = float(ss(u / .5) * ss((1 - u) / .45))
            if d.hands == "mouth":
                body.drop[q] += min(depth * .3, d.leg * .28) * w
            else:
                body.drop[q] += drop * w
                body.lean[q] += lean * w
        lift = max(2, k_end - ka)
        for q in range(ka, k_end):
            u = float(ss((q - ka) / lift))
            self.pos[q] = rest * (1 - u) + carry_point(body, q, r) * u
            self.held[q] = who
        self.hold(who, k0, k_end, max(1, ka - k0), 0, attach=ka)
        self.holder, self.k, self.grip = who, k_end, k_end
        self.ev(self.f(x.t0 + (x.t1 - x.t0) * .55) / fps, "grab", .7, prop=self.p.kind, who=who)

    def toss_up(self, x, who, impulses):
        body, r, fps, b = self.bodies[who], self.p.size, self.fps, x.beat
        d = body.d
        a, z = self.f(x.t0), self.f(x.t0 + .45)
        self.fill(a)
        self.carry(a, z, dz=lambda q: np.array([0, 0, -.16 * d.H * math.sin(math.pi * (q - a) / max(1, z - a)) + .10 * d.H * ((q - a) / max(1, z - a)) ** 3]))
        for q in range(a, z):
            body.drop[q] += .09 * d.H * math.sin(math.pi * (q - a) / max(1, z - a))
        self.k = z
        t_rel = z / fps
        self.let_go(t_rel)
        T = .95
        p0 = self.pos[z - 1].copy()
        head = np.array([*body.root[min(self.n - 1, z)], 0]) + np.array([*(d.torso * math.sin(d.lean) + d.half) * np.array([math.cos(body.yaw[z - 1]), math.sin(body.yaw[z - 1])]), d.H - d.head * .05 + r])
        t_hit = t_rel + T
        goal = carry_point(body, min(self.n - 1, self.f(t_hit)), r) if b.outcome in ("", "catch") else head if b.outcome == "bonk" else p0
        path = P.arc(p0, goal, T, fps)
        m = min(self.n - z, len(path))
        self.pos[z:z + m], self.free[z:z + m] = path[:m], True
        self.roll[z:] += np.minimum(np.arange(self.n - z) / fps, T) * 5
        self.k = z + m
        self.ev(t_rel, "toss", .8, prop=self.p.kind, who=who)
        if b.outcome in ("", "catch"):
            self.grip = self.k
            self.hold(who, self.f(t_hit - .25), self.k, int(.2 * fps))
            impulses.append((who, t_hit, -.08))
            self.ev(t_hit, "catch", .7, prop=self.p.kind, who=who)
            return
        if b.outcome == "bonk":
            impulses.append((who, t_hit, -.40))
            self.ev(t_hit, "bonk", 1.2, prop=self.p.kind, who=who)
        self.loose(t_hit, goal, x.land, 2.6 if b.outcome == "bonk" else -1.0, max(1.2, math.dist(x.land, goal[:2]) / 1.9))

    def pass_on(self, x, who, impulses):
        """Throw, give or drop."""
        b, fps, r = x.beat, self.fps, self.p.size
        body = self.bodies[who]
        t0 = x.t1 - DUR["give"] if b.verb == "give" and not b.duration else x.t0        # walks up to somebody first
        t_rel = t0 + (.45 if b.verb != "drop" else .15)
        to = b.to or b.target
        if b.verb == "give" and to in self.bodies and to != who and x.land is None:
            return self.hand_over(t0, x.t1, who, to)
        k0 = self.f(t0)
        self.fill(k0)
        z = self.f(t_rel)
        y = body.yaw[k0]
        wind = body.d.H * (.16 if b.verb == "throw" else .02)
        self.carry(k0, z, dz=lambda q: np.array([-math.cos(y), -math.sin(y), .5]) * wind * math.sin(math.pi * min(1, (q - k0) / max(1, z - k0) * 1.15)))
        self.k = z
        t_rel = z / fps
        self.let_go(t_rel)
        p0 = self.pos[z - 1].copy()
        goal = b.to or b.target
        other = goal if goal in self.bodies and goal != who else None
        if other and b.verb != "drop" and x.land is None:
            T = flight(math.dist(p0[:2], self.bodies[other].root[min(self.n - 1, z)]))
            kc = min(self.n - 1, self.f(t_rel + T))
            end = carry_point(self.bodies[other], kc, r)
            m = kc - z
            path = P.arc(p0, end, T, fps)
            self.ev(t_rel, "toss", 1, prop=self.p.kind, who=who)
            self.roll[z:] += np.minimum(np.arange(self.n - z) / fps, T) * 7
            m = min(self.n - z, len(path))
            self.pos[z:z + m], self.free[z:z + m] = path[:m], True
            self.k = z + m
            self.holder, self.grip = other, self.k
            self.hold(other, self.k - int(.3 * fps), self.k, int(.25 * fps))
            impulses.append((other, t_rel + T, -.10 * min(2, mass(self.p))))
            self.ev(t_rel + T, "catch", .7, prop=self.p.kind, who=other)
            return
        if other:                                            # thrown at somebody who does not catch it
            o = self.bodies[other]
            T = flight(math.dist(p0[:2], o.root[min(self.n - 1, z)]))
            kc = min(self.n - 1, self.f(t_rel + T))
            hit = np.array([*o.root[kc], o.d.H - o.d.head])
            hit[:2] += (p0[:2] - hit[:2]) / max(1e-6, math.dist(p0[:2], hit[:2])) * (o.d.head * .8 + r)
            path = P.arc(p0, hit, T, fps)
            m = min(self.n - z, len(path))
            self.pos[z:z + m], self.free[z:z + m] = path[:m], True
            self.k, self.holder = z + m, None
            self.ev(t_rel, "toss", 1, prop=self.p.kind, who=who)
            self.ev(t_rel + T, "bonk", 1.0, prop=self.p.kind, who=other)
            impulses.append((other, t_rel + T, -.30))
            self.loose(t_rel + T, hit, x.land, 1.6, 1.3)
            return
        if b.verb == "throw":
            self.ev(t_rel, "toss", 1, prop=self.p.kind, who=who)
        self.loose(t_rel, p0, x.land, 2.4 if b.verb == "throw" else 0.0, max(.9, math.dist(x.land, p0[:2]) / 2.2))

    def hand_over(self, t0, t1, who, other):
        """Held out, taken hold of by the other, let go, drawn in: for a moment both have it, and it is never in the air by itself."""
        fps, r = self.fps, self.p.size
        a, z = self.f(t0), max(self.f(t0) + 8, self.f(t1))
        self.fill(a)
        m = z - a
        k_out, k_take, k_free = (a + int(v * m) for v in HANDOVER)
        end = min(self.n - 1, z)
        p0, p1 = carry_point(self.bodies[who], a, r), carry_point(self.bodies[other], end, r)
        between = (p0 + p1) / 2 + np.array([0, 0, .05])
        for k in range(a, min(self.n, z)):
            u, v = float(ss((k - a) / max(1, k_out - a))), float(ss((k - k_free) / max(1, z - k_free)))
            self.pos[k] = p0 + (between - p0) * u + (p1 - between) * v
            self.held[k] = who if k < (k_take + k_free) // 2 else other
        self.hold(who, self.grip, min(self.n, k_free + int(.20 * fps)), 0, int(.20 * fps), carry=True)        # the fingers open only once the other one has it
        if self.bodies[other].d.spec.wings:                  # the beak takes hold; the wings come up under it and stay until it is safe
            e = min(self.n, z + int(.35 * fps))
            self.reach[other].append({"k0": max(0, k_out - int(.16 * fps)), "k1": e, "in": max(2, k_take - k_out + int(.10 * fps)), "out": max(2, int(.30 * fps)), "pos": self.pos, "size": r, "prop": self.p.id, "carry": True, "wing": True})
        self.hold(other, k_out - int(.10 * fps), z, max(2, k_take - k_out + int(.10 * fps)))
        self.k, self.holder, self.grip = min(self.n, z), other, min(self.n, z)
        self.ev(k_take / fps, "grab", .5, prop=self.p.kind, who=other)

    def haul(self, x, who):
        """Pushed or pulled. Hands (or a forehead) touch first, effort builds, then the object breaks loose and follows."""
        h, p, fps, r = x.haul, self.p, self.fps, self.p.size
        body = self.bodies[who]
        if h.helps:                                          # somebody else's haul moves the load; this one has a place on it
            return self.hands_on(x, who)
        if self.holder:
            self.let_go(x.t0, 0)
            self.holder = None
        k_grip, k_move, k_end = self.f(x.t0 + h.t_grip), self.f(x.t0 + h.t_move), self.f(x.t0 + h.t_end)
        self.fill(k_move)
        n2 = np.array(h.dir)
        a, b = np.array(h.start), np.array(h.push_to)
        t = np.arange(k_move, k_end) / fps - x.t0
        s = h.progress(t)
        self.pos[k_move:k_end, :2] = a + (b - a) * s[:, None]
        self.pos[k_move:k_end, 2] = r
        D = math.dist(a, b)
        rolls = p.kind in ("ball", "mango", "apple", "egg", "rock", "log", "barrel")
        self.axis[self.f(x.t0):] = math.atan2(n2[1], n2[0])
        base = self.roll[max(0, k_move - 1)]
        if rolls:
            self.roll[k_move:k_end] = base + D * s / r
        else:                                                # a heavy box rocks as it is worked loose
            t0 = np.arange(k_grip, k_move) / fps
            self.roll[k_grip:k_move] = base + .05 * np.sin(t0 * 17) * np.linspace(0, 1, len(t0)) * min(1, h.load * 1.4)
        self.roll[k_end:] = self.roll[k_end - 1] if k_end > k_move else base
        out = coast(h, fps)
        m = min(self.n - k_end, len(out))
        if m > 0:
            self.pos[k_end:k_end + m, :2] = b + n2 * out[:m, None]
            self.pos[k_end:k_end + m, 2] = r
            if rolls:
                self.roll[k_end:k_end + m] += out[:m] / r
                self.roll[k_end + m:] = self.roll[k_end + m - 1]
        self.k = k_end + max(0, m)
        self.rest = np.array([*self.pos[self.k - 1][:2], r]) if self.k else self.rest
        self.pos[self.k:] = self.rest                       # the hands leave it where it came to rest
        self.hands_on(x, who)
        if h.load > .3:
            self.ev(k_move / fps, "release", min(1.0, .4 + .4 * h.load), prop=p.kind, who=who)
        pace = np.linalg.norm(np.diff(self.pos[k_move:max(self.k, k_move + 2), :2], axis=0), axis=1)[::2]        # what is heard follows how fast it really moves
        self.ev(k_move / fps, "roll" if rolls else "drag", min(1.0, .5 + .3 * h.load), prop=p.kind, dur=round((self.k - k_move) / fps, 2), pace=[round(float(v / max(1e-6, pace.max())), 2) for v in pace])

    def hands_on(self, x, who):
        """Where this one touches a load that is pushed or pulled, on the side it stands on."""
        h, p, fps, r, body = x.haul, self.p, self.fps, self.p.size, self.bodies[who]
        n2 = np.array(h.dir)
        k_grip, k_end = self.f(x.t0 + h.t_grip), self.f(x.t0 + h.t_end)
        side = np.array([-n2[1], n2[0]])
        if h.aside <= 0:
            a, z = self.f(x.t0 + h.t_grip - .45), self.f(x.t0 + h.t_end + .40)
            self.by[a:z] = np.char.add(self.by[a:z], f"|{who}|")
        near = -1 if not h.pull else 1
        pts = np.zeros((self.n, 2, 3))
        flat = body.d.hands != "mouth"
        w = min(r * .62, body.d.show * 1.1) if flat else 0
        reach = r * (LOG if p.kind == "log" else .8)
        for q in range(2):
            off = (1 if q == 0 else -1) * w * (-1 if h.pull else 1) + float(np.clip(h.aside, -reach, reach))
            pts[:, q, :2] = self.pos[:, :2] + n2 * (near * (side_of(p, h.c.height) + (body.d.limb if flat else 0)) - slant(p) * off) + side * off
            pts[:, q, 2] = np.maximum(self.pos[:, 2] - r + h.c.height, body.d.limb)
        surface = pts.mean(axis=1)
        if not flat and not h.pull:                          # the head is thrown into it: cheek and snout give way, the load does not
            t = np.arange(self.n) / fps - x.t0
            pts[:, :, :2] += (n2 * body.d.head * .16)[None, None] * np.clip(.5 + .5 * effort(h, t), 0, 1)[:, None, None]
        self.hold(who, k_grip - int(.32 * fps), k_end + (2 if flat else int(.35 * fps)), int(.30 * fps), int((.05 if flat else .35) * fps), pts=pts, haul="pull" if h.pull else "push", surface=surface, dir=n2)
        self.ev(k_grip / fps, "grab", .35, prop=p.kind, who=who)
        if h.load > .3:                                      # one creak for every heave, at the moment the weight goes in
            one = (h.t_move - h.t_grip) / h.tries
            for q in range(h.tries):
                self.ev(x.t0 + h.t_grip + (q + .40) * one, "strain", min(1.2, h.load) * (.7 + .3 * (q + 1) / h.tries), who=who)

    def eat(self, x, who):
        """Bites shrink the object until it is gone."""
        body, fps = self.bodies[who], self.fps
        if self.holder != who:
            self.grab(type(x)(x.beat, x.t0, x.t0 + min(.8, (x.t1 - x.t0) * .4)), who)
        a, b = self.k if self.k > self.f(x.t0) else self.f(x.t0), self.f(x.t1 - .15)
        self.fill(a)
        d = body.d
        for q in range(a, b):
            u = (q - a) / max(1, b - a)
            up = float(ss(u / .22))
            y = body.yaw[q]
            c = carry_point(body, q, self.p.size)
            if d.hands != "mouth":
                lip = d.torso * math.sin(d.lean) + d.neck * d.spec.neck_fwd + d.mouth * .92 + self.p.size
                m = np.array([body.root[q, 0] + math.cos(y) * lip, body.root[q, 1] + math.sin(y) * lip, d.H - d.head * 1.45 + body.air[q] - body.drop[q]])
                sho = np.array([body.root[q, 0], body.root[q, 1], d.foot + d.leg + d.torso * .86 + body.air[q] - body.drop[q]])
                sho[:2] += np.array([math.cos(y), math.sin(y)]) * d.torso * .86 * math.sin(d.lean)
                m = sho + (m - sho) * min(1, d.arm * .92 / max(1e-6, np.linalg.norm(m - sho)))          # short arms: the head comes down to meet the food
                c = c * (1 - up) + m * up
            self.pos[q], self.held[q] = c, who
            self.gone[q] = min(1, math.floor(max(0, u - .28) / .72 * 3 + .001) / 3 + (1 if u > .97 else 0))
        bites = [a + int((.28 + .24 * i) * (b - a)) for i in range(3)]
        for q in bites:
            self.ev(q / fps, "crunch", .8, who=who)
        self.gone[b:] = 1
        self.k = b
        self.hold(who, self.grip, a + int(.95 * (b - a)), 0, int(.1 * fps), carry=True)
        self.holder = None
        self.rest = self.pos[max(0, b - 1)].copy()


def prop_tracks(scene, chars, bodies, timed, n, fps, physics: str = "cartoon"):
    reach, events, impulses, out = {c: [] for c in chars}, [], [], {}

    def ev(t, kind, s=1.0, **kw):
        events.append({"t": round(float(t), 4), "kind": kind, "strength": round(float(s), 3), **kw})

    tracks = {p.id: Track(p, bodies, n, fps, ev, reach, STYLES[physics]) for p in scene.props}
    for x in timed:
        tr, who = tracks.get(x.prop), x.beat.character
        if tr is None or who not in bodies:
            continue
        v = x.beat.verb
        if v == "grab":
            if tr.holder != who:
                tr.grab(x, who)
        elif v == "toss_up" and tr.holder == who:
            tr.toss_up(x, who, impulses)
        elif v in ("throw", "give", "drop") and tr.holder == who:
            tr.pass_on(x, who, impulses)
        elif v in ("push", "pull") and x.haul:
            tr.haul(x, who)
        elif v == "eat":
            tr.eat(x, who)
    for pid, tr in tracks.items():
        tr.fill(n)
        tr.let_go(n / fps + 1, 0)
        out[pid] = {"pos": tr.pos, "roll": tr.roll, "axis": tr.axis, "held": tr.held, "free": tr.free, "gone": tr.gone, "by": tr.by}
    for c in reach:
        reach[c].sort(key=lambda q: q["k0"])
    return out, reach, events, impulses


def attach_mouths(props: dict, actors: dict, bodies: dict, scene, fps: float) -> None:
    """An object held in the mouth is fixed to the mouth itself, so it follows every nod."""
    size = {p.id: p.size for p in scene.props}
    for pid, tr in props.items():
        for c, a in actors.items():
            d = bodies[c].d
            on = tr["held"] == c
            if d.hands != "mouth" or not on.any():
                continue
            H, pit = a.head[:, 0], a.head[:, 1]
            aim = np.c_[np.cos(H) * np.cos(pit), np.sin(H) * np.cos(pit), -np.sin(pit)]
            lip = a.joints[:, J["head"]] + aim * (d.mouth + size[pid] * .55) - np.array([0, 0, d.head * .30])
            lip[:, 2] = np.maximum(lip[:, 2], size[pid])
            old = tr["pos"].copy()
            edges = np.flatnonzero(np.diff(np.r_[0, on.astype(int), 0]))
            for s, e in zip(edges[::2], edges[1::2]):
                w = np.clip((np.arange(e - s) + 1) / max(1, .12 * fps), 0, 1)[:, None] if s else np.ones((e - s, 1))
                tr["pos"][s:e] = old[s:e] * (1 - w) + lip[s:e] * w
                m = min(len(old) - e, int(.18 * fps))           # after letting go, ease from the real mouth into the flight path
                if m > 0:
                    gap = tr["pos"][e - 1] - old[e - 1]
                    tr["pos"][e:e + m] += gap * (1 - ss((np.arange(m) + 1) / m))[:, None]
                if s and s < len(old):
                    a.reach_error[s:e] = np.maximum(a.reach_error[s:e], np.linalg.norm(tr["pos"][s:e] - lip[s:e], axis=1) * (np.arange(e - s) > .2 * fps))
