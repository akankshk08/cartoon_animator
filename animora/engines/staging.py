"""Does the picture show what happens? For every action with a decisive moment (hands on a load, an impact, an embrace, an object that
changes hands) this finds the moment, draws rough masks of all bodies and objects as the camera sees them, and measures how much of
the actor, the partner, the object and the point of contact is really visible. Bodies are discs and thick lines, tails and long
snouts included, painted from far to near."""
from __future__ import annotations
import math
from dataclasses import dataclass, field
import cv2
import numpy as np
from .qa_motion import issue, muzzle_points
from .schedule import DUR, TRAVEL
from .skeleton import J, Dims

ROWS = 108                                                       # height of the masks
LEAST = {"actor": .34, "partner": .30, "prop": .38, "contact": .5}   # share that has to be seen; found by comparing with rendered pictures (docs/ACTING.md)
CHAINS = (("hips", "chest", "neck", "head"), ("chest", "l_sho", "l_elb", "l_hand"), ("chest", "r_sho", "r_elb", "r_hand"), ("hips", "l_hip", "l_knee", "l_foot"), ("hips", "r_hip", "r_knee", "r_foot"))


@dataclass
class Moment:
    """One decisive moment of a beat."""
    beat: str
    what: str
    who: str
    frames: list[int]
    partner: str | None = None
    prop: str | None = None
    points: dict[int, np.ndarray] = field(default_factory=dict)  # frame -> where the touch is


def between(a, b) -> np.ndarray:
    return (np.asarray(a) + np.asarray(b)) / 2


def touch_point(bake, dims, who: str, prop: str, k: int) -> np.ndarray:
    a, d, q = bake.actors[who], dims[who], np.asarray(bake.props[prop]["pos"][k])
    tips = [a.joints[k, J["l_hand"]], a.joints[k, J["r_hand"]]] if d.hands == "hands" else [a.joints[k, J["head"]]]
    if d.muzzle and d.hands != "hands":
        tips = list(muzzle_points(a, d, k)[0])
    tip = min(tips, key=lambda p: np.linalg.norm(p - q))
    way = tip - q
    return q + way / max(1e-6, np.linalg.norm(way)) * min(np.linalg.norm(way), bake.sizes.get(prop, .15))


def moments(bake, dims) -> list[Moment]:
    """What an audience has to see, for every beat that has a decisive moment."""
    out, f = [], lambda t: int(min(bake.n - 1, max(0, round(t * bake.fps))))
    for x in bake.timed:
        b, v = x.beat, x.beat.verb
        if b.kind != "action" or b.character not in bake.actors or x.led:
            continue
        me, other = b.character, next((q for q in (b.target, b.to) if q in bake.actors and q != b.character), None)
        if x.haul and x.prop:
            h = x.haul
            m = Moment(b.id, v, me, [f(x.t0 + h.t_grip + .1), f(x.t0 + h.t_move + .1), f(x.t0 + (h.t_move + h.t_end) / 2)], None, x.prop)
        elif v == "hug" and other:
            m = Moment(b.id, v, me, [f(x.t1 - q) for q in (1.5, 1.1, .8)], other)
        elif v == "give" and other and x.prop:
            m = Moment(b.id, v, me, [f(x.t1 - DUR["give"] * q) for q in (.6, .47)], other, x.prop)
        elif v in ("high_five", "punch") and other:
            m = Moment(b.id, v, me, [f((max(x.t0, x.t1 - DUR.get(v, 1)) + x.t1) / 2)], other)
        elif v == "fall":
            low = x.t0 + float(np.argmin(bake.actors[me].joints[f(x.t0):f(x.t1) + 1, J["head"], 2])) / bake.fps
            m = Moment(b.id, v, me, [f(x.t0 + .25), f(low)])
        elif v == "chase" and other:
            m = Moment(b.id, v, me, [f(x.t0 + (x.t1 - x.t0) * q) for q in (.35, .6)], other)
        elif v in ("grab", "eat") and x.prop:
            on = np.flatnonzero(np.asarray(bake.props[x.prop]["held"][f(x.t0):f(x.t1) + 1]) == me)
            m = Moment(b.id, v, me, [f(x.t0) + int(on[0])] if len(on) else [f((x.t0 + x.t1) / 2)], None, x.prop)
        elif v in ("jump", "roar", "climb", "fly"):
            m = Moment(b.id, v, me, [f((x.t0 + x.t1) / 2)])
        else:
            continue
        m.frames = sorted(set(m.frames))
        for k in m.frames:
            if v in ("hug", "high_five", "punch"):
                m.points[k] = between(bake.actors[me].joints[k, J["chest"]], bake.actors[other].joints[k, J["chest"]])
            elif m.prop and v != "eat":
                m.points[k] = touch_point(bake, dims, me, m.prop, k)
        out.append(m)
    return out


def body_lines(a, d, k: int) -> list[tuple[np.ndarray, float]]:
    """(points, radius) of every stroke that makes up a body."""
    P, limb = a.joints[k], d.limb * 1.15
    out = [(P[J["head"]][None], d.head * .95)]
    if d.family not in ("quad", "snake"):
        out += [(P[[J[n] for n in c]], d.girth * .85 if c[0] == "hips" and c[1] == "chest" else limb) for c in CHAINS]
    if a.x_spine is not None:
        out.append((a.x_spine[k], d.girth * .95))
    if a.x_legs is not None and d.family == "quad":
        out += [(leg, limb) for leg in a.x_legs[k]]
    if a.x_neckline is not None:
        out.append((a.x_neckline[k], d.girth * .55))
    if a.x_tail is not None:
        out.append((a.x_tail[k], limb * .7))
    if a.x_wings is not None:
        out += [(w, limb * 1.6) for w in np.asarray(a.x_wings[k]).reshape(2, -1, 3)]
    if a.x_cloth is not None:
        out += [(ring, limb * .7) for ring in np.asarray(a.x_cloth[k])]
    if d.muzzle:
        at, r = muzzle_points(a, d, k)
        out += [(p[None], float(q)) for p, q in zip(at, r)]
    return out


def strokes(img, cam, i: int, lines, value: int, aspect: float) -> None:
    f = .5 / math.tan(math.radians(cam.fov[i]) / 2)
    W = int(ROWS * aspect)
    for pts, r in lines:
        q, z = cam.project(np.asarray(pts), i)
        if (z < .15).any():
            q, z = q[z >= .15], z[z >= .15]
        if not len(q):
            continue
        px = np.clip(np.c_[q[:, 0] * ROWS + W / 2, q[:, 1] * ROWS + ROWS / 2] + ROWS, -9999, 9999).astype(int)      # one picture of margin on each side
        rad = max(1, int(round(r / float(np.median(z)) * f * ROWS)))
        for p in px:
            cv2.circle(img, tuple(int(v) for v in p), rad, value, -1)
        for p, s in zip(px[:-1], px[1:]):
            cv2.line(img, tuple(int(v) for v in p), tuple(int(v) for v in s), value, rad * 2)


def masks(cam, i: int, bake, dims, k: int) -> tuple[np.ndarray, dict[str, int], dict[str, np.ndarray]]:
    """Who owns each picture element, the number that stands for everyone, and everyone's own full mask. A margin of one picture is
    kept around the frame, so that a body half outside is known to be half outside."""
    aspect = cam.aspect
    shape = (3 * ROWS, int(ROWS * aspect) + 2 * ROWS)
    things = []
    for c, a in bake.actors.items():
        things.append((float(cam.project(a.joints[k, [J["hips"]]], i)[1][0]), c, body_lines(a, dims[c], k)))
    for p, tr in bake.props.items():
        if tr["gone"][k] < 1:
            at, r = np.asarray(tr["pos"][k], float), bake.sizes.get(p, .15)
            z = float(cam.project(at[None], i)[1][0])
            if tr["held"][k] in bake.actors:
                body = float(cam.project(bake.actors[tr["held"][k]].joints[k, [J["hips"]]], i)[1][0])
                z = body - .01 if z < body + .55 * dims[tr["held"][k]].girth else z      # in front of its holder, unless it hangs on the far side
            things.append((z, p, [(bake.body_of(p, k), r)]))
    owner, ids, full = np.zeros(shape, np.uint8), {}, {}
    for n, (_, name, lines) in enumerate(sorted(things, key=lambda q: -q[0]), 1):
        ids[name] = n
        one = np.zeros(shape, np.uint8)
        strokes(one, cam, i, lines, 1, aspect)
        full[name] = one > 0
        owner[full[name]] = n
    return owner, ids, full


def share(owner, ids, full, name: str) -> float:
    """How much of somebody is inside the frame and in front of the others."""
    if name not in ids or not full[name].any():
        return 0.0
    inside = np.s_[ROWS:2 * ROWS, ROWS:owner.shape[1] - ROWS]
    return float((owner[inside] == ids[name]).sum() / full[name].sum())


def blockers(m: Moment, owner, ids, full, bake) -> list[str]:
    mine = full[m.who] | full[m.prop] if m.prop in full else full[m.who]
    return [n for n, v in sorted(ids.items()) if mine.any() and n in bake.actors and n not in (m.who, m.partner) and (owner[mine] == v).mean() > .12]


def look(m: Moment, cam, a: int, b: int, bake, dims) -> list[dict]:
    """What one shot (frames a..b) shows of a moment: a list with the visible shares, one entry per decisive frame inside the shot."""
    out = []
    for k in m.frames:
        if not a <= k < b:
            continue
        owner, ids, full = masks(cam, k - a, bake, dims, k)
        seen = {"actor": share(owner, ids, full, m.who)}
        if m.partner:
            seen["partner"] = share(owner, ids, full, m.partner)
            if m.what == "hug":                                  # two bodies in each other's arms cover one another; together they are the picture
                both = full[m.who] | full[m.partner]
                inside = np.s_[ROWS:2 * ROWS, ROWS:owner.shape[1] - ROWS]
                seen["partner"] = max(seen["partner"], float(np.isin(owner[inside], [ids[m.who], ids[m.partner]]).sum() / both.sum()) if min(seen.values()) > .15 else 0)
                seen["actor"] = max(seen["actor"], seen["partner"])
        if m.prop:
            seen["prop"] = share(owner, ids, full, m.prop)
        if k in m.points:
            q, _ = cam.project(m.points[k][None], k - a)
            x, y = int(q[0, 0] * ROWS + int(ROWS * cam.aspect) / 2 + ROWS), int(q[0, 1] * ROWS + ROWS / 2 + ROWS)
            ok = ROWS <= y < 2 * ROWS and ROWS <= x < owner.shape[1] - ROWS
            mine = [ids[n] for n in (m.who, m.partner, m.prop) if n in ids]
            seen["contact"] = float(np.isin(owner[max(0, y - 2):y + 3, max(0, x - 2):x + 3], mine).mean()) if ok else 0.0
        out.append({"frame": k, **{n: round(v, 2) for n, v in seen.items()},
                    "covered_by": blockers(m, owner, ids, full, bake)})
    return out


def enough(s: dict, m: Moment | None = None) -> bool:
    need = dict(LEAST)
    if m and m.what in ("grab", "eat"):                          # a detail shot shows the object and the hand, not the whole person
        need["actor"] = .10
    return all(s[n] >= v for n, v in need.items() if n in s)


def headless(shot, cam, bake, a: int, b: int, dims) -> float:
    """How many neighbours fill a part of the picture while their head is cut off by its edge. This is about taste, not a fault: it only
    decides between framings that are otherwise equally good."""
    if shot.type in ("insert", "extreme_close_up", "over_shoulder", "establishing") or not hasattr(cam, "eye"):
        return 0.0
    k, n = (a + b) // 2, 0
    owner, ids, _ = masks(cam, k - a, bake, dims, k)
    inside = owner[ROWS:2 * ROWS, ROWS:owner.shape[1] - ROWS]
    for c, act in bake.actors.items():
        if c != shot.subject and (inside == ids[c]).mean() > .07:
            q, _ = cam.project(act.joints[k, [J["head"]]], k - a)
            n += abs(q[0, 1]) > .5 or abs(q[0, 0]) > cam.aspect / 2
    return .45 * n


def crowded(m: Moment, s: dict) -> bool:
    """Seen well enough to be understood, and still a bystander stands in the picture of it."""
    return bool(s["covered_by"]) and (s["actor"] < .62 or s.get("prop", 1) < .62)


def check_action(shot, cam, bake, a: int, b: int, dims) -> list[dict]:
    """The shot that was made for a beat must show its decisive moments. A shot of somebody who watches is not asked for them."""
    if shot.type == "reaction" or not hasattr(cam, "eye"):
        return []
    out = []
    for m in moments(bake, dims):
        if m.beat != shot.start_beat or shot.subject not in (None, m.who, m.partner):
            continue
        got = look(m, cam, a, b, bake, dims)
        if shot.type == "insert":                                # a detail on purpose
            bad = [s for s in got if s.get("contact", 1) < LEAST["contact"] or s.get("prop", 1) < .25]
        else:
            bad = [s for s in got if not enough(s, m)]
        if bad:
            w = min(bad, key=lambda s: min(s[n] / v for n, v in LEAST.items() if n in s))
            part = min((n for n in LEAST if n in w), key=lambda n: w[n] / LEAST[n])
            out.append(issue("action_hidden", "warning", shot.id, f"The {m.what} is hard to see: only {w[part] * 100:.0f}% of the {part} is visible at {w['frame'] / bake.fps:.1f}s", "turn",
                             depth=max(0.0, 1 - w[part] / LEAST[part]), beat=m.beat, who=m.who, covered_by=w["covered_by"], part=part))
    return out


def coverage(items: list[dict], bake, dims) -> list[dict]:
    """For every decisive moment of a scene: which shot is on screen, and whether it shows it. This is about the finished cut, so a
    moment that falls into a reaction shot counts as not shown unless another of its frames is seen."""
    out = []
    for m in moments(bake, dims):
        best, where = None, []
        for it in items:
            got = look(m, it["cam"], it["a"], it["b"], bake, dims)
            if got:
                where.append(it["shot"].id)
            for s in got:
                if it["shot"].type == "insert":
                    ok = s.get("contact", 1) >= LEAST["contact"] and s.get("prop", 1) >= .25
                else:
                    ok = enough(s, m)
                if best is None or ok > best["ok"]:
                    best = {**s, "ok": ok}
        out.append({"beat": m.beat, "action": m.what, "who": m.who, "shots": where, "shown": bool(best and best["ok"]), **({"seen": {n: best[n] for n in LEAST if n in best}} if best else {})})
    return out


def in_the_way(bake, items: list[dict], dims) -> list[dict]:
    """Bystanders that cover an action, worst first."""
    out = []
    for it in items:
        for f in check_action(it["shot"], it["cam"], bake, it["a"], it["b"], dims):
            q = f["facts"]
            out += [{**f, "facts": {**q, "blocker": c}} for c in q["covered_by"]]
        for m in moments(bake, dims):
            if m.beat == it["shot"].start_beat and it["shot"].type not in ("insert", "reaction"):
                for s in look(m, it["cam"], it["a"], it["b"], bake, dims):
                    if enough(s, m) and crowded(m, s):
                        f = issue("action_crowded", "warning", it["shot"].id, f"Somebody stands in the picture of the {m.what}", "turn", depth=.3 * (1 - s["actor"]), beat=m.beat, who=m.who)
                        out += [{**f, "facts": {**f["facts"], "blocker": c}} for c in s["covered_by"]]
        for f in it.get("bad", []):                              # a face that no camera could free
            if f["code"] == "face_hidden" and it["shot"].subject in bake.actors:
                k = (it["a"] + it["b"]) // 2
                who = it["shot"].subject
                owner, ids, _ = masks(it["cam"], k - it["a"], bake, dims, k)
                q, _ = it["cam"].project(bake.actors[who].joints[k, [J["head"]]], k - it["a"])
                x, y = int(q[0, 0] * ROWS + int(ROWS * it["cam"].aspect) / 2 + ROWS), int(q[0, 1] * ROWS + ROWS / 2 + ROWS)
                part = owner[max(0, y - 6):y + 7, max(0, x - 6):x + 7]
                out += [{**f, "facts": {"beat": it["shot"].start_beat, "who": who, "depth": .5, "blocker": c}} for c in bake.actors if c != who and part.size and (part == ids[c]).mean() > .1]
    return sorted(out, key=lambda f: -f["facts"]["depth"])


def last_place(bake, c: str, t: float) -> str | None:
    """The walk or run that brought somebody to where they stand at time t."""
    hit = [x for x in bake.timed if x.beat.character == c and x.beat.verb in TRAVEL and not x.way and x.t1 <= t + .1]
    return hit[-1].beat.id if hit else None
