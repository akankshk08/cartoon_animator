"""Two bodies that touch: both take part, the arms or the head go where the other body really is, and the touch is held long
enough to read before both let go."""
from __future__ import annotations
import math
import numpy as np
from .locomotion import ss
from .physics import bend
from .schedule import DUR
from .skeleton import J

IN, OUT = .50, .45             # seconds to close the arms, and to open them again


def hugs(timed, bodies):
    """(beat, who, the other one, first and last moment of the touch)."""
    for x in timed:
        b = x.beat
        if b.verb == "hug" and b.target in bodies and b.target != b.character and b.character in bodies:
            t1 = max(x.t0, x.t1 - (b.duration or DUR["hug"]))
            yield x, b.character, b.target, t1 + IN, max(t1 + IN + .3, x.t1 - OUT)


def belly(body, k: int) -> tuple[np.ndarray, float]:
    """Middle and radius of the part of a body that others put their arms round."""
    d, y = body.d, body.yaw[k]
    fwd = np.array([math.cos(y), math.sin(y), 0])
    low = body.drop[k] * .8
    if d.family == "quad":
        return np.array([*body.root[k], d.foot + d.leg * 1.05 + d.girth * .3 - low]) + fwd * (d.half + d.girth * .25), d.girth * 1.05
    if d.family == "snake":
        return np.array([*body.root[k], d.H * .45 - low]), d.girth * 1.1
    return np.array([*body.root[k], d.foot + d.leg + d.torso * .56 - low]) + fwd * d.torso * .56 * math.sin(d.lean), d.girth


def carried(prop: dict, c: str, a: int, z: int) -> str | None:
    return next((p for p, tr in prop.items() if (tr["held"][a:z] == c).any()), None)


def embrace(timed, bodies: dict, prop: dict, reach: dict, sizes: dict, fps: float, n: int) -> list[dict]:
    """Adds the reaching of both people to the plan, before the skeletons are solved. Returns where and when they touch."""
    out = []
    for x, who, other, t0, t1 in hugs(timed, bodies):
        for me, you, late in ((who, other, 0.0), (other, who, .16)):
            body, o = bodies[me], bodies[you]
            d = body.d
            a, k0, k1 = (body.i(v) for v in (t0 - IN + late, t0 + late, t1 - late * .5))
            z = min(n, k1 + int(OUT * fps))
            if z <= k0:
                continue
            pts = np.zeros((n, 2, 3))
            load = carried(prop, me, k0, k1)
            w = np.zeros(n)
            w[a:z] = np.minimum(ss((np.arange(a, z) - a) / max(1, k0 - a)), ss((z - np.arange(a, z)) / max(1, z - k1)))
            mid, r = belly(o, k0)
            to = mid[:2] - body.root[k0]
            far = float(np.linalg.norm(to))
            go = to / max(1e-6, far)
            left = np.array([-go[1], go[0], 0])
            if d.hands == "hands":
                lean, drop = bend(d, max(.05, far - r * .2), mid[2] + d.torso * .05)
                drop = min(.62 * d.leg, drop + .7 * max(0, d.hip + d.torso * .86 - o.d.H))      # goes down to somebody small
                body.lean[a:z] += lean * .9 * w[a:z]
                body.drop[a:z] += drop * w[a:z]
            for k in range(a, z):
                m, r = belly(o, k)
                for h, s in ((0, 1), (1, -1)):                    # one arm higher than the other, both round the far side
                    pts[k, h] = m + left * s * (r + d.limb * .1) + np.array([*go, 0]) * r * .35 + np.array([0, 0, .10 * s * d.torso])
                if d.hands == "mouth":                            # no arms: chin over the other's shoulder
                    pts[k, :] = m + left * r * .75 + np.array([0, 0, r * .95])
            if load:                                              # the object goes to one hand and out of the way; the other arm hugs
                tr, size = prop[load], sizes[load]
                old = tr["pos"].copy()
                side = np.zeros((n, 3))                           # an arm that hangs down a little behind the hip, clear of both faces
                side[:, :2] = body.root - (left * (d.girth * .95 + size * .5) + np.array([*go, 0]) * (d.girth * .35 + size * .6))[:2]
                side[:, 2] = np.maximum(size, d.foot + d.leg - body.drop + d.torso * .86 * np.cos(np.minimum(1.2, body.lean)) - d.arm * .92 - size * .3)
                stay = np.flatnonzero((tr["held"][k1:] != me) | (np.linalg.norm(body.root[k1:] - body.root[k1], axis=1) > .05))
                rest = k1 + int(stay[0]) if len(stay) else n + int(fps)
                low = np.where(np.arange(n) >= k1, (1 - ss((np.arange(n) - rest + .4 * fps) / (.4 * fps))), 0.0)      # still close together: the object stays at the side, not in the other's face
                on = np.flatnonzero((tr["held"] == me) & (np.maximum(w, low) > 0))
                tr["pos"][on] += np.maximum(w, low)[on, None] * (side - old)[on]
                for r_ in reach[me]:
                    if r_.get("carry") or "attach" in r_:
                        r_.setdefault("free", []).append((a, max(z, min(n, rest))))
                pts[a:z, 0] = pts[a:z, 0] * w[a:z, None] + (old[a:z] + left * size * .80) * (1 - w[a:z, None])
                if d.hands == "hands":
                    reach[me].append({"k0": a, "k1": z, "in": 0, "out": 0, "pts": pts, "only": 0, "size": 0})
            else:
                put = {"k0": a, "k1": z, "in": max(1, k0 - a), "out": max(1, z - k1), "pts": pts, "size": 0}
                if d.hands == "hands":                            # one arm lets go after the other
                    for h in (0, 1):
                        reach[me].append({**put, "only": h, "k0": a + h * int(.08 * fps), "k1": min(n, z + (1 - h) * int(.14 * fps))})
                else:
                    reach[me].append(put)
            if d.spec.wings:                                      # wings close round the other body like arms
                round_ = pts.copy()
                for k in range(a, z):
                    m, r = belly(o, k)
                    for h, s in ((0, 1), (1, -1)):
                        round_[k, h] = m + left * s * r * 1.05 + np.array([*go, 0]) * r * .55 + np.array([0, 0, r * .25])
                reach[me].append({"k0": a, "k1": min(n, z + int(.12 * fps)), "in": max(1, k0 - a), "out": max(1, z - k1), "pts": round_, "size": 0, "wing": True, "carry": True})
            reach[me].sort(key=lambda q: q["k0"])
        out.append({"kind": "hug", "beat": x.beat.id, "who": who, "other": other, "k0": bodies[who].i(t0 + .16), "k1": bodies[who].i(t1 - .08)})
    return out


def gaps(contacts: list[dict], actors: dict, dims: dict) -> None:
    """Measures every planned touch on the finished skeletons: metres between the two surfaces, 0 = touching."""
    from .qa_motion import body_points, muzzle_points
    for c in contacts:
        best = None
        for me, you in ((c["who"], c["other"]), (c["other"], c["who"])):
            d, A, ks = dims[me], actors[me], range(c["k0"], max(c["k0"] + 1, c["k1"]))
            pts, r = body_points(actors[you], dims[you])
            g = []
            for k in ks:
                tips = [(A.joints[k, J[s + "_hand"]], d.limb * 1.2) for s in "lr"] if d.hands == "hands" else [(q, rr) for q, rr in zip(*muzzle_points(A, d, k))] if d.muzzle else []
                tips.append((A.joints[k, J["head"]], d.head))
                g.append(min(float((np.linalg.norm(pts[k] - q, axis=1) - r - rr).min()) for q, rr in tips))
            worst = float(np.quantile(np.maximum(0, g), .9))
            best = worst if best is None else min(best, worst)
        c["gap"] = round(best, 3)
