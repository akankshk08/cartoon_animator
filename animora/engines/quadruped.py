"""Four-legged animals: footfall patterns, a flexible spine, hocks, and a head that carries and carries out the acting."""
from __future__ import annotations
import math
import numpy as np
from .locomotion import Body, cheat, same_side, ss, wrap
from .rigs import manner
from .skeleton import J, JOINTS, chain, ik, unit

# When each foot lands within one stride: hind left, hind right, front left, front right. Duty = share of the stride on the ground.
GAITS = {"walk": ((.0, .5, .25, .75), .64, 2.35), "run": ((.0, .13, .48, .62), .34, 4.1)}
PITCH_UP = np.array([0, 0, 1.0])


class QuadBody(Body):
    legs = 4

    @property
    def turn_rate(self) -> float:
        """Radians per second. A heavy animal needs longer to bring its body round; a light one is as quick as before."""
        return 4.2 / max(1.0, self.style.weight) ** .9

    def stance(self, f, pos, yaw):
        s, front = (1 if f % 2 == 0 else -1), f >= 2
        along = self.d.half * (1 if front else -1.06) + .03 * self.d.H * (1 if f in (0, 3) else -1)
        w = self.d.hipw * (.92 if front else 1.0) * s
        return np.array([pos[0] + math.cos(yaw) * along - math.sin(yaw) * w, pos[1] + math.sin(yaw) * along + math.cos(yaw) * w, self.d.foot])

    def travel(self, t0, t1, to, gait, face=None, avoid=(), prog=None, way=None):
        """A long body cannot spin on the spot: it steps round first, then sets off, and squares up at the end."""
        a = self.i(t0)
        p0, p1 = self.root[a], np.array(to, float)
        if way is None and np.linalg.norm(p1 - p0) < .05:
            return
        aim = (p1 if way is None else np.array(way[min(len(way) - 1, 6)])) - p0
        go = face if prog else cheat(math.atan2(aim[1], aim[0]), .10, 2.4)
        dy = abs(wrap(go - self.yaw[a]))
        lead = 0.0
        if dy > .25:
            lead = min((t1 - t0) * .55, max(.30, dy / self.turn_rate))
            self.turn(t0, go, lead)
        super().travel(t0 + lead, t1, to, gait, go if way is None else None, avoid, prog, way)
        if way is not None:
            go = self.yaw[self.i(t1)]
        if face is not None and abs(wrap(face - go)) > .2:
            self.turn(t1, face, abs(wrap(face - go)) / self.turn_rate)

    def _steps(self, a, b, D, S, N, path, go, end, inv, run, gait):
        phase, duty, k_stride = GAITS["run" if run else "walk"]
        strides = max(1, round(D / (self.d.leg * k_stride)))
        P = D / strides
        n = self.n
        self.gait[a:] = self.gait[a] + np.interp(np.arange(n - a), [inv(q * P / 12) - a for q in range(12 * strides + 1)], np.arange(12 * strides + 1) / 12)
        for f in self.F:
            lands = sorted({round(min(1.0, (m + phase[f]) / strides), 5) for m in range(strides + 1)} | {1.0})
            lands = [q for q in lands if q * D > .10 * P]
            lands = [q for i, q in enumerate(lands) if i == len(lands) - 1 or lands[i + 1] - q > .22 / strides]
            if lands[0] * D - (1 - duty) * P > .45 * duty * P:   # setting off: a short first step, or the body outruns the foot
                lands.insert(0, (.14 + .12 * (f % 2)) * P / D)
            last = a
            for i, q in enumerate(lands):
                s1 = q * D
                s0 = max(0.0, s1 - (1 - duty) * P)
                k0 = max(last, inv(s0) - (1 if run else 0))
                k1 = max(k0 + 2, inv(s1) if q < 1 else b)
                final = i == len(lands) - 1
                mid = path(D if final else min(D, s1 + duty * P / 2))[0]
                self._swing(f, k0, min(k1, n - 1), self.stance(f, mid, end if final else go(min(D, s1 + duty * P / 2))), self.d.leg * (.42 if run else .22), gait)
                last = min(k1, n - 1)
                self.event(last / self.fps, "footstep", (.7 if run else .38) * self.style.weight, gait=gait, x=float(mid[0]))
        for k in range(a, b):                                    # the spine stores and releases each bound
            env = ss((k - a) / (.18 * self.fps)) * ss((b - k) / (.22 * self.fps))
            c = 2 * math.pi * self.gait[k]
            if run:
                self.air[k] += max(0, math.sin(c - 1.0)) * .16 * self.d.leg * env * self.style.bounce
                self.rear[k] += .13 * math.sin(c + .5) * env * self.style.exaggeration
            else:
                self.rear[k] += .025 * math.sin(2 * c) * env

    def turn(self, t, yaw, dur=.38):
        a = self.i(t)
        y0 = self.yaw[a]
        dy = wrap(yaw - y0)
        if abs(dy) < .12:
            return
        m = max(4, int(max(dur, abs(dy) / self.turn_rate) * self.fps))
        self.yaw[a:] = y0 + dy * ss(np.arange(self.n - a) / m)
        if abs(dy) < .25 or self.sitting[a] > .5:
            return
        rounds = max(1, math.ceil(abs(dy) / .95))                # diagonal pairs step round, never more than a leg can reach
        for q in range(2 * rounds):
            u0, u1 = q / (2 * rounds), (q + 1) / (2 * rounds)
            ahead = y0 + dy * float(ss(min(1, u1 + .5 / (2 * rounds))) if q < 2 * rounds - 2 else 1)
            for f in ((0, 3) if q % 2 == 0 else (1, 2)):
                self._swing(f, a + int(u0 * m), a + max(int(u0 * m) + 2, int(u1 * m)), self.stance(f, self.root[a], ahead), .14 * self.d.leg)
            self.event(t + u1 * m / self.fps, "footstep", .3 * self.style.weight, gait="walk", x=float(self.root[a, 0]))

    def rear_up(self, t0, t1, angle):
        a, b = self.i(t0), self.i(t1)
        for k in range(a, b):
            u = (k - a) / max(1, b - a)
            self.rear[k] += angle * ss(u / .28) * ss((1 - u) / .30)


def dog_leg(hip, foot, leg, fwd, front: bool):
    """Hip, knee, hock and foot. Hind legs fold forward at the knee and back at the hock; front legs only at the elbow."""
    if front:
        elbow, end = ik(hip, foot, leg * .52, leg * .52, -fwd + PITCH_UP * .1, 1.10)
        return hip, elbow, elbow + (end - elbow) * .62, end
    v = hip - foot
    hock = foot + unit(v + PITCH_UP * leg * .25 - fwd * leg * .42) * leg * .34
    knee, end = ik(hip, hock, leg * .40, leg * .42, fwd, 1.10)
    return hip, knee, end, foot + (end - hock)


def frame_of(yaw):
    return np.array([math.cos(yaw), math.sin(yaw), 0]), np.array([-math.sin(yaw), math.cos(yaw), 0])


def pose(ch, body, act: dict, reach: list, hand, n: int, fps: float):
    """act: tracks prepared by performance.py (lean, side, drop, pitch, yaw, roll, squash, gestures)."""
    d, t = body.d, np.arange(n) / fps
    joints = np.zeros((n, len(JOINTS), 3))
    head, err = np.zeros((n, 3)), np.zeros(n)
    spine, legs, tail0 = np.zeros((n, 7, 3)), np.zeros((n, 4, 4, 3)), np.zeros((n, 3))
    neckline = np.zeros((n, 5, 3))
    sq = act["squash"]
    st, own = body.style, manner(ch)
    supple = {"slim": 1.2, "athletic": 1.05, "barrel": .6}.get(ch.appearance.build, .8) * float(np.clip(1.25 - .25 * st.weight, .7, 1.15))      # cats and foxes run with the whole back, a pig and a cow with the legs
    heavy = float(np.clip(st.weight - .6, 0, 1.2))
    from .face import smooth
    go_ = smooth((body.moving == 1).astype(float)[:, None], fps * .12)[:, 0]
    for k in range(n):
        y, S, L = body.yaw[k], body.sitting[k], body.lying[k]
        fwd, left = frame_of(y)
        root = np.array([*body.root[k], 0.])
        feet = body.feet[k]
        rear = body.rear[k] + act["rear"][k]
        hgt = lambda pair, off: d.foot + math.sqrt(max((.5 * d.leg) ** 2, (d.leg * 1.03) ** 2 - max(0, max(np.linalg.norm(feet[q, :2] - (root + fwd * off)[:2]) for q in pair) - d.hipw) ** 2)) - .03 * d.leg
        low = act["drop"][k]
        zh = hgt((0, 1), -d.half) + body.air[k] - low
        zs = hgt((2, 3), d.half) * 1.04 + body.air[k] - low + act["bow"][k]
        zh = zh * (1 - S) + (d.girth * .95 + d.foot * .3) * S
        zh, zs = (z * (1 - L) + (d.girth * .98 + body.air[k]) * L for z in (zh, zs))
        turn_ = 2 * math.pi * body.gait[k]
        flex = .19 * supple * math.sin(turn_ - .94) * (body.moving[k] == 2)
        walks = go_[k]                                           # the weight goes over the shoulder that stands; heavy animals take it over slowly and sink into it
        long = d.length * (1 + flex) / math.sqrt(sq[k])
        pelvis = root - fwd * d.half * (1 - .20 * S) + PITCH_UP * zh
        aim = unit(fwd * long * .98 + PITCH_UP * (zs - zh))
        if rear > .02:                                           # rears up around the hips
            c, s = math.cos(rear), math.sin(rear)
            aim = unit(aim * c + PITCH_UP * s)
        side = left * act["side"][k] * d.half
        chest = pelvis + aim * long * (1 - .10 * S) + (left * math.sin(turn_ - .5) * (.10 + .16 * heavy) - PITCH_UP * (.06 + .10 * heavy) * max(0, math.sin(2 * turn_ + .6))) * d.girth * walks
        pelvis = pelvis + left * math.sin(turn_ - 1.9) * (.08 + .10 * heavy) * d.girth * walks      # and the hips follow the shoulders
        if rear < -.02:
            chest[2] += rear * d.half * .5
        arch = (.05 + 3.4 * max(0, -flex) - 1.3 * max(0, flex)) * d.girth + act["lean"][k] * d.girth * -.25
        up = unit(np.cross(aim, left) * -1 if np.cross(aim, left)[2] < 0 else np.cross(aim, left))
        for q, u in enumerate(np.linspace(0, 1, 7)):
            spine[k, q] = pelvis + (chest - pelvis) * u + up * arch * math.sin(math.pi * u) + side * math.sin(math.pi * u)
        # neck and head: lowered to sniff or grab, stretched to look proud
        hp, hy, hr = act["pitch"][k], act["yaw"][k], act["roll"][k]
        lift = act["reachup"][k] + body.reachup[k] - act["lean"][k] * .8 + .32 * own["carriage"] * (1 - L)
        hp -= .10 * own["carriage"] * (1 - L)
        ne = d.spec.neck_fwd
        nd = unit(fwd * (ne + .25 * max(0, -lift)) + PITCH_UP * (1 - ne * .55 + .45 * lift) + aim * .15)
        base = chest + aim * d.girth * .35 + up * d.girth * .35
        nl = d.neck + d.head * .55
        c = base + nd * nl
        c[2] = min(c[2], max(d.H * 1.02 + body.air[k] + max(0, rear) * long, base[2]))
        goal, w, size = _mouth_goal(reach, k)
        face = np.array([math.cos(y + hy), math.sin(y + hy), 0])
        if goal is not None:
            away = unit(goal - base)
            want = goal - unit(away * .75 + face * .4 - PITCH_UP * .15) * (d.mouth + size * .6)
            v = want - base
            far = np.linalg.norm(v)
            want = base + v * min(1, (nl * 1.75 + d.girth * .4) / max(far, 1e-6))
            c = c * (1 - w) + want * w
            dirn = unit(goal - c + away * d.mouth * 2)
            hp = hp * (1 - w) + -math.asin(np.clip(dirn[2], -1, 1)) * w
            hy = hy * (1 - w) + same_side(wrap(math.atan2(dirn[1], dirn[0]) - y), hy) * w
        c[2] = max(c[2], d.head * .92)
        neckline[k] = [base + (c - base) * u - up * d.neck * .22 * math.sin(math.pi * u) * (1 if goal is None else .3) for u in np.linspace(0, .85, 5)]
        head[k] = (y + hy, hp, hr)
        paws = act["rear"][k] if body.moving[k] else rear        # the bounding of a run does not lift the paws by itself
        if paws > .02:
            body.planted[k, 2:] = False
        elif act["paw_w"][k] > .01 and not body.moving[k]:
            body.planted[k, 3] = False
        jt = joints[k]
        jt[J["hips"]], jt[J["chest"]], jt[J["neck"]], jt[J["head"]] = pelvis, chest, base, c
        for f in range(4):
            s, front = (1 if f % 2 == 0 else -1), f >= 2
            hip = (chest - aim * d.girth * .15 if front else pelvis + aim * d.girth * .10) + left * s * d.hipw - up * d.girth * .22
            foot = feet[f].copy()
            if front and paws > .02:
                lift_to = hip + fwd * d.leg * (.55 + .12 * math.sin(t[k] * 9 + f)) - PITCH_UP * d.leg * (.35 + .2 * math.sin(t[k] * 9 + f * 2))
                w2 = float(ss(paws / .35))
                foot = foot * (1 - w2) + lift_to * w2
            if f == 3 and act["paw_w"][k] > .01 and not body.moving[k]:
                g = hand[k, 1]
                goal2 = hip + (fwd * max(.15, g[0]) - left * g[1] * .5 + PITCH_UP * (g[2] * .75 - .10)) * d.leg * 1.05
                foot = foot * (1 - act["paw_w"][k]) + goal2 * act["paw_w"][k]
            if S > .01 and not front:
                foot = foot + (fwd * d.leg * .55 + left * s * d.girth * .35) * S * 0
            if L > .01:
                loose = hip + (fwd * (.55 if front else -.55) + left * s * .45 + PITCH_UP * .35 * math.sin(t[k] * 24 + f)) * d.leg
                foot = foot * (1 - L) + np.array([*loose[:2], max(d.foot, loose[2])]) * L
            legs[k, f] = dog_leg(hip, foot, d.leg, fwd, front)
            body.peel(k, f, legs[k, f, 3] - foot)
        for f, nm in enumerate(("l_hip l_knee l_foot", "r_hip r_knee r_foot", "l_sho l_elb l_hand", "r_sho r_elb r_hand")):
            for q, name in zip((0, 1, 3), nm.split()):
                jt[J[name]] = legs[k, f, q]
        tail0[k] = pelvis - aim * d.girth * .72 + up * d.girth * .42
    extra = {"spine": spine, "legs": legs, "neckline": neckline, "tail": tail(ch, body, tail0, act, n, fps)}
    if d.spec.wings:
        extra["wings"] = wings(d, body, joints, act, n, fps)
    return joints, head, err, extra


def _mouth_goal(reach, k):
    """Where the mouth or forehead must go at frame k, how firmly, and the size of the object. Carried objects ride along by themselves."""
    for r in reach:
        if not r["k0"] <= k < r["k1"] or r.get("carry") or r.get("wing"):
            continue
        w = min(1, (k - r["k0"]) / max(1, r["in"])) if r["in"] else 1.0
        w = min(w, (r["k1"] - k) / max(1, r["out"])) if r["out"] else w
        at = r.get("attach")
        if at is not None:                                       # picks it up, then lifts the head again
            if k >= at:
                w = 1 - (k - at) / max(1, r["k1"] - at)
            return r["pos"][max(0, at - 1)], float(ss(w)), r["size"]
        if "pts" in r:
            return r["pts"][k].mean(axis=0), float(ss(w)), 0.0
        return r["pos"][k], float(ss(w)), r["size"]
    return None, 0.0, 0.0


TAILS = {"long": (.62, 9, .30), "tuft": (.62, 9, .28), "brush": (.58, 7, .20), "curl": (.20, 6, .8), "puff": (.10, 2, .7), "heavy": (.78, 9, -.10), "none": (.01, 2, 0)}


def tail(ch, body, base, act, n, fps, scale=1.0):
    """Rest shape by species, swayed by mood, then simulated so that it drags, whips and settles."""
    d, a = body.d, ch.appearance
    L, m, rise = TAILS[a.tail]
    L *= d.H * scale * (1.25 if a.rig in ("dinosaur", "dragon") else 1.0)
    aim = np.zeros((n, m, 3))
    curl = manner(ch)["tail_curl"] * (a.tail in ("long", "tuft", "brush"))
    t = np.arange(n) / fps
    for k in range(n):
        fwd, left = frame_of(body.yaw[k])
        wag = act["wag"][k]
        for j in range(m):
            u = (j + 1) / m
            swing = (.10 * math.sin(t[k] * 1.3 - u * 1.8) + wag * .75 * math.sin(t[k] * (6 + 7 * wag) - u * 1.5)) * (.35 + .65 * u)
            swing += .22 * math.sin(2 * math.pi * body.gait[k] - u * 2) * (body.moving[k] > 0)
            if a.tail == "curl":
                q = u * 2 * math.pi * 1.35
                aim[k, j] = unit(-fwd * .55 + left * math.cos(q) + PITCH_UP * math.sin(q))
                continue
            curve = rise + {"long": 1.15, "tuft": .95, "brush": .75, "heavy": .18}.get(a.tail, 0) * u ** 2 - (.55 * (1 - u) if a.tail in ("long", "tuft") else 0) + act["mood"][k] * .5 + curl * (.20 + .75 * u ** 1.5)
            aim[k, j] = unit(-fwd + left * swing + PITCH_UP * curve)
    return chain(base, aim, max(L, .02), m, fps, {"heavy": 7.5, "curl": 16, "puff": 16}.get(a.tail, 9.5), .5, 1.2 if a.tail != "curl" else 0, floor=d.limb * .9)


def wings(d, body, joints, act, n, fps, reach=()):
    """Folded against the body at rest; they beat in the air and half open when the character is excited."""
    out = np.zeros((n, 2, 4, 3))
    t = np.arange(n) / fps
    from .face import smooth
    flap = smooth(body.flap[:, None], fps * .06)[:, 0]
    for k in range(n):
        fwd, left = frame_of(body.yaw[k])
        root = joints[k, J["chest"]] + PITCH_UP * d.girth * .55 - fwd * d.girth * .1
        beat = math.sin(t[k] * 2 * math.pi * 2.6)
        for h, s in enumerate((1, -1)):
            w = max(flap[k], .35 * max(0, act["wag"][k] - .2), act["wing"][k, h] if "wing" in act else 0)
            g = d.girth
            fold = [root + left * s * g * .5, root + left * s * g * 1.1 - fwd * d.H * .10 + PITCH_UP * d.H * .20, root + left * s * g * 1.25 - fwd * d.H * .33 + PITCH_UP * d.H * .15, root + left * s * g * 1.15 - fwd * d.H * .54 - PITCH_UP * d.H * .02]
            if not d.family == "quad":                            # a bird's wing hangs along its side
                fold = [root + left * s * g * .62 + fwd * g * .15, root + left * s * g * 1.02 - PITCH_UP * d.H * .10, root + left * s * g * 1.04 - fwd * d.H * .10 - PITCH_UP * d.H * .23, root + left * s * g * .86 - fwd * d.H * .22 - PITCH_UP * d.H * .33]
            up = .35 + .75 * beat
            lag = .35 + .75 * math.sin(t[k] * 2 * math.pi * 2.6 - .9)
            open_ = [fold[0], fold[0] + (left * s * .30 + PITCH_UP * .30 * up) * d.H - fwd * .02 * d.H, fold[0] + (left * s * .62 + PITCH_UP * (.30 * up + .25 * lag)) * d.H - fwd * .10 * d.H, fold[0] + (left * s * .85 + PITCH_UP * (.30 * up + .55 * lag)) * d.H - fwd * .22 * d.H]
            out[k, h] = np.array(fold) * (1 - w) + np.array(open_) * w
            for r in reach:                                       # a wing works like an arm: from the shoulder round and under what it takes
                if r.get("wing") and r["k0"] <= k < r["k1"]:
                    v = float(ss(min(1, (k - r["k0"]) / r["in"])) * ss(min(1, (r["k1"] - k) / r["out"])))
                    tip = r["pts"][k, h] if "pts" in r else r["pos"][k] - PITCH_UP * r["size"] * .62 + left * s * r["size"] * .55 + fwd * r["size"] * .15
                    a, far = fold[0], float(np.linalg.norm(tip - fold[0]))
                    tip = a + (tip - a) * min(1, .62 * d.H / max(1e-6, far))
                    bow = -PITCH_UP * d.H * .10 + left * s * d.girth * .35
                    take = [a, a + (tip - a) * .36 + bow, a + (tip - a) * .72 + bow * .7, tip]
                    out[k, h] = out[k, h] * (1 - v) + np.array(take) * v
    return out
