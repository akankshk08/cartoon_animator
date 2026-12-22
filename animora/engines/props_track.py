"""Plays every prop through the scene: held, tossed, thrown, dropped, grabbed, pushed."""
from __future__ import annotations
import math
import numpy as np
from . import props as P
from .locomotion import ss
from .schedule import parse_xy


def carry_point(body, k: int, size: float) -> np.ndarray:
    d, y = body.d, body.yaw[k]
    L = body.lying[k]
    z = d.foot + d.leg + d.torso * .52 + body.air[k] - body.drop[k] - (d.leg * .75 if body.sitting[k] > .5 else 0) + .10 * d.torso * math.sin(k * .02)
    bob = 0.0
    if body.moving[k]:
        clear = max(0, min(body.feet[k, 0, 2], body.feet[k, 1, 2]) - d.foot)
        bob = clear * .8
    fwd = d.girth * .95 + size * .9 + body.lean[k] * d.torso * .6
    if L > 0:
        z = z * (1 - L) + (size + .01) * L
        fwd = fwd * (1 - L) + d.H * .95 * L
    return np.array([body.root[k, 0] + math.cos(y) * fwd, body.root[k, 1] + math.sin(y) * fwd, max(size, z + bob)])


def prop_tracks(scene, chars, bodies, timed, n, fps):
    out, reach, events, impulses = {}, {c: [] for c in chars}, [], []

    def ev(t, kind, s=1.0, **kw):
        events.append({"t": round(float(t), 4), "kind": kind, "strength": round(float(s), 3), **kw})

    for p in scene.props:
        r = p.size
        pos, roll, free = np.zeros((n, 3)), np.zeros(n), np.zeros(n, bool)
        axis, held = np.zeros(n), np.full(n, "", dtype="U48")
        holder = p.held_by if p.held_by in chars else None
        rest = np.array([*(p.at or (0, 0)), r], float)
        k = 0
        grip = 0                                             # first frame of the current hold

        def hold_until(k1, k_in=0):
            for q in range(k, k1):
                pos[q] = carry_point(bodies[holder], q, r)
                held[q] = holder

        def fill(k1):
            nonlocal k
            k1 = max(k, min(n, k1))
            if holder:
                hold_until(k1)
            else:
                pos[k:k1] = rest
            k = k1

        def let_go(t, soft=.14):
            if holder:
                reach[holder].append({"k0": grip, "k1": min(n, int(t * fps)), "in": 0, "out": int(soft * fps) if soft else 0, "pos": pos, "size": r})

        def bounce(t, start, target, vz, T):
            nonlocal k, rest
            path, dist, hits = P.bounce_path(start, target, r, vz, T, fps)
            k0 = int(t * fps)
            m = min(n - k0, len(path))
            pos[k0:k0 + m] = path[:m]
            roll[k0:] = roll[max(0, k0 - 1)]
            roll[k0:k0 + m] += dist[:m] / r
            roll[k0 + m:] = roll[k0 + m - 1]
            axis[k0:] = math.atan2(target[1] - start[1], target[0] - start[0])
            free[k0:k0 + m] = True
            for ht, hs in hits:
                if ht > .05:
                    ev(t + ht, "bounce", hs, prop=p.kind, x=float(start[0] + (target[0] - start[0]) * min(1, ht / T)))
            ev(t + .05, "roll", .5, prop=p.kind, dur=round(T, 2))
            k = k0 + m
            rest = np.array([*path[-1][:2], r])

        for x in timed:
            b = x.beat
            who = b.character
            if b.kind != "action" or who not in bodies:
                continue
            body = bodies[who]
            mine = holder == who
            if b.verb == "grab" and (b.target in (p.id, None)) and holder is None:
                fill(int(x.t0 * fps))
                t_at = x.t0 + (x.t1 - x.t0) * .55
                ka = int(t_at * fps)
                depth = max(0, body.d.foot + body.d.leg + body.d.torso * .3 - rest[2])
                k_end = min(n, int(x.t1 * fps))
                for q in range(int(x.t0 * fps), k_end):      # crouch and lean toward it, then rise
                    u = (q / fps - x.t0) / (x.t1 - x.t0)
                    w = float(ss(u / .5) * ss((1 - u) / .45))
                    body.drop[q] += min(depth * .55, body.d.leg * .62) * w
                    body.lean[q] += .75 * w * min(1, depth / (.4 * body.d.H))
                fill(ka)
                holder, grip = who, int(x.t0 * fps)
                lift = max(2, k_end - ka)
                frm = rest.copy()
                for q in range(ka, k_end):
                    u = float(ss((q - ka) / lift))
                    pos[q] = frm * (1 - u) + carry_point(body, q, r) * u
                    held[q] = who
                reach[who].append({"k0": grip, "k1": k_end, "in": max(1, ka - grip), "out": 0, "pos": pos, "size": r})
                k = grip = k_end
                ev(t_at, "grab", .7, prop=p.kind, who=who)
            elif b.verb == "toss_up" and mine:
                t_rel = x.t0 + .45
                fill(int(x.t0 * fps))
                a, z = int(x.t0 * fps), int(t_rel * fps)
                for q in range(a, z):                         # anticipation: dip, then throw
                    u = (q - a) / max(1, z - a)
                    pos[q] = carry_point(body, q, r) + np.array([0, 0, -.16 * body.d.H * math.sin(math.pi * u) + .10 * body.d.H * u ** 3])
                    held[q] = who
                    body.drop[q] += .09 * body.d.H * math.sin(math.pi * u)
                k = z
                let_go(t_rel)
                T = .95
                p0 = pos[z - 1].copy()
                head = np.array([*body.root[min(n - 1, z)], body.d.hip + body.d.torso + body.d.head * 1.72 + r])
                goal = carry_point(body, min(n - 1, int((t_rel + T) * fps)), r) if b.outcome in ("", "catch") else head if b.outcome == "bonk" else p0
                path = P.arc(p0, goal, T, fps)
                m = min(n - z, len(path))
                pos[z:z + m], free[z:z + m] = path[:m], True
                roll[z:] += np.minimum(np.arange(n - z) / fps, T) * 5
                k = z + m
                ev(t_rel, "toss", .8, prop=p.kind, who=who)
                t_hit = t_rel + T
                if b.outcome in ("", "catch"):
                    grip = k
                    reach[who].append({"k0": int((t_hit - .25) * fps), "k1": k, "in": int(.2 * fps), "out": 0, "pos": pos, "size": r})
                    impulses.append((who, t_hit, -.08))
                    ev(t_hit, "catch", .7, prop=p.kind, who=who)
                else:
                    holder = None
                    if b.outcome == "bonk":
                        impulses.append((who, t_hit, -.40))
                        ev(t_hit, "bonk", 1.2, prop=p.kind, who=who)
                    to = parse_xy(b.target) or (float(p0[0] + 2), float(p0[1]))
                    bounce(t_hit, goal, to, 2.6 if b.outcome == "bonk" else -1.0, max(1.2, math.dist(to, goal[:2]) / 1.9))
            elif b.verb in ("throw", "give", "drop") and mine:
                t_rel = x.t0 + (.45 if b.verb != "drop" else .15)
                fill(int(t_rel * fps))
                let_go(t_rel)
                p0 = pos[k - 1].copy()
                other = b.target if b.target in bodies and b.target != who else None
                if other and b.verb != "drop":
                    T = .45 if b.verb == "give" else max(.5, math.dist(p0[:2], bodies[other].root[k]) / 4.2)
                    kc = min(n - 1, int((t_rel + T) * fps))
                    goal = carry_point(bodies[other], kc, r)
                    if b.verb == "give":
                        m = kc - k
                        path = np.array([p0 + (goal - p0) * float(ss(q / max(1, m))) for q in range(m + 1)])
                    else:
                        path = P.arc(p0, goal, T, fps)
                        ev(t_rel, "toss", 1, prop=p.kind, who=who)
                    m = min(n - k, len(path))
                    pos[k:k + m], free[k:k + m] = path[:m], b.verb == "throw"
                    k += m
                    holder, grip = other, k
                    reach[other].append({"k0": max(0, k - int(.3 * fps)), "k1": k, "in": int(.25 * fps), "out": 0, "pos": pos, "size": r})
                    ev(t_rel + T, "catch", .7, prop=p.kind, who=other)
                else:
                    y = body.yaw[k]
                    to = parse_xy(b.target) or (p0[0] + math.cos(y) * .7, p0[1] + math.sin(y) * .7)
                    holder = None
                    bounce(t_rel, p0, to, 2.4 if b.verb == "throw" else 0.0, max(.9, math.dist(to, p0[:2]) / 2.2))
            elif b.verb in ("push", "pull") and b.target == p.id:
                fill(int(x.t0 * fps))
                a, z = int(x.t0 * fps), min(n, int(x.t1 * fps))
                off = body.d.girth + r * 1.05 + .12 * body.d.H
                start = rest.copy()
                for q in range(a, z):
                    y = body.yaw[q]
                    want = np.array([body.root[q, 0] + math.cos(y) * off, body.root[q, 1] + math.sin(y) * off, r])
                    pos[q] = start * (1 - ss((q - a) / (.3 * fps))) + want * ss((q - a) / (.3 * fps))
                k, rest = z, pos[z - 1].copy()
                hands = pos + np.array([0, 0, r * .5])
                reach[who].append({"k0": a, "k1": z, "in": int(.25 * fps), "out": int(.2 * fps), "pos": hands, "size": r})
                ev(x.t0 + .2, "drag", .7, prop=p.kind, dur=round(x.t1 - x.t0 - .3, 2))
        fill(n)
        let_go(n / fps + 1, 0)
        out[p.id] = {"pos": pos, "roll": roll, "axis": axis, "held": held, "free": free}
    for c in reach:
        reach[c].sort(key=lambda q: q["k0"])
        reach[c][:] = [q for q in reach[c] if q["k1"] > q["k0"]]
    return out, reach, events, impulses
