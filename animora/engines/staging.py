"""Does the picture show what happens? An action is told in phases (phases.py). For each of them this measures, over a few frames in
a row and across the real cuts, whether the people, the object and the touch are inside the picture, uncovered and big enough.

Four questions are kept apart: how big something is, whether something covers it, whether two surfaces really touch, and whether that
touch can be seen. What was not measured is unknown, and what is unknown never passes. One evaluator serves both the check of a
single shot (check_action) and the check of the finished cut (coverage)."""
from __future__ import annotations
from dataclasses import dataclass, field, replace
import numpy as np
from . import phases as plans
from .masks import ROWS, body_lines, clear, extent, frame_of, masks, place, share
from .phases import Phase, unsupported
from .qa_motion import body_points, issue, muzzle_points
from .schedule import TRAVEL
from .skeleton import J, Dims

LEAST = {"actor": .34, "partner": .30, "prop": .38, "contact": .5, "face": .45, "partner_face": .45}   # share that has to be seen; found by comparing with rendered pictures (docs/ACTING.md)
WORDS = {"actor": "the one who acts", "partner": "the other person", "prop": "the object", "contact": "the touch", "face": "the first face", "partner_face": "the second face"}
DETAILS = ("insert", "extreme_close_up")                         # shots that show a part on purpose
TOUCHING = {"push", "pull", "hug", "high_five", "punch", "grab"}


@dataclass
class Moment:
    """One action of the script that has to be seen, with its phases."""
    beat: str
    what: str
    who: str
    frames: list[int]                                            # the middle of every phase
    partner: str | None = None
    prop: str | None = None
    points: dict[int, np.ndarray] = field(default_factory=dict)  # frame -> where the touch is
    phases: list[Phase] = field(default_factory=list)


def between(a, b) -> np.ndarray:
    return (np.asarray(a) + np.asarray(b)) / 2


def tips(a, d: Dims, k: int) -> list[tuple[np.ndarray, float]]:
    """What a body can touch with: hands, or mouth and forehead, and the ends of its wings."""
    out = [(a.joints[k, J["l_hand"]], d.limb * 1.2), (a.joints[k, J["r_hand"]], d.limb * 1.2)] if d.hands == "hands" else [(a.joints[k, J["head"]], d.head)]
    if d.hands != "hands":
        if d.muzzle:
            out += list(zip(*muzzle_points(a, d, k)))
        y, p = a.head[k, 0], a.head[k, 1]                        # the lips
        out.append((a.joints[k, J["head"]] + np.array([np.cos(y) * np.cos(p), np.sin(y) * np.cos(p), -np.sin(p)]) * d.mouth * .8 - [0, 0, d.head * .25], d.head * .3))
    if a.x_wings is not None:
        out += [(w[-1], d.limb * 1.6) for w in np.asarray(a.x_wings[k]).reshape(2, -1, 3)]
    return [(np.asarray(p, float), float(r)) for p, r in out]


def surface(bake, prop: str, p: np.ndarray, k: int) -> tuple[np.ndarray, float]:
    """(nearest point of an object's surface, distance to it)."""
    line, r = bake.body_of(prop, k), bake.sizes.get(prop, .15)
    q = line[int(np.argmin(np.linalg.norm(line - p, axis=1)))]
    if len(line) > 1:                                            # a log: the nearest point of its middle line, not of a few beads
        u = line[-1] - line[0]
        q = line[0] + u * float(np.clip((p - line[0]) @ u / (u @ u), 0, 1))
    way = p - q
    if prop in bake.boxes:                                       # flat sides: up on the edge of a box is still at the box
        near = np.clip(way, -r, r)
        out = float(np.linalg.norm(way - near))
        return q + near, out or float(np.abs(way).max()) - r
    far = float(np.linalg.norm(way))
    return q + way / max(1e-6, far) * min(far, r), far - r


def touch_point(bake, dims, who: str, prop: str, k: int) -> np.ndarray:
    return touch_prop(bake, dims, who, prop, k)[0]


def touch_prop(bake, dims, who: str, prop: str, k: int) -> tuple[np.ndarray, float]:
    """(point, gap in metres) where somebody is closest to an object."""
    return touches_prop(bake, dims, who, prop, k)[0]


def touches_prop(bake, dims, who: str, prop: str, k: int) -> list[tuple[np.ndarray, float]]:
    """The same for both hands, or for snout, lips, forehead and wings: closest first."""
    found = []
    for p, r in tips(bake.actors[who], dims[who], k):
        q, far = surface(bake, prop, p, k)
        found.append((q, max(0.0, far - r)))
    return sorted(found, key=lambda v: v[1])


def touch_body(bake, dims, a: str, b: str, k: int) -> list[tuple[np.ndarray, float]]:
    """The same for two people: every hand, mouth or wing of one against the body of the other, both ways, closest first."""
    out = []
    for me, you in ((a, b), (b, a)):
        act = bake.actors[you]
        one = replace(act, **{n: v[k:k + 1] for n, v in vars(act).items() if v is not None})
        pts, r = body_points(one, dims[you])
        for p, rr in tips(bake.actors[me], dims[me], k):
            gap = np.linalg.norm(pts[0] - p, axis=1) - r - rr
            i = int(np.argmin(gap))
            way = p - pts[0, i]
            out.append((pts[0, i] + way / max(1e-6, float(np.linalg.norm(way))) * min(float(np.linalg.norm(way)), r[i]), max(0.0, float(gap[i]))))
    return sorted(out, key=lambda v: v[1])


def reach(d: Dims) -> float:
    """Gap up to which two drawn surfaces read as touching."""
    return .05 + .03 * d.H


def moments(bake, dims) -> list[Moment]:
    """What an audience has to see, for every action that has phases."""
    out = []
    for x in bake.timed:
        b = x.beat
        if b.kind != "action" or b.character not in bake.actors or x.led:
            continue
        got = plans.of(x, bake)
        if got is None:
            continue
        other, prop, ph = got
        mid = lambda p: (lambda r: r[len(r) // 2])(p.frames(bake.fps, bake.n))
        m = Moment(b.id, b.verb, b.character, sorted({mid(p) for p in ph}), other, prop, phases=ph)
        for k in m.frames:
            if prop:
                m.points[k] = touch_point(bake, dims, m.who, prop, k)
            elif other and b.verb in TOUCHING:
                m.points[k] = touch_body(bake, dims, m.who, other, k)[0][0]
        out.append(m)
    return out


def blockers(m: Moment, owner, ids, full, bake) -> list[str]:
    mine = full[m.who] | full[m.prop] if m.prop in full else full[m.who]
    return [n for n, v in sorted(ids.items()) if mine.any() and n in bake.actors and n not in (m.who, m.partner) and (owner[mine] == v).mean() > .12]


def head_seen(owner, ids, full, cam, i: int, bake, dims, c: str, k: int) -> tuple[float, float]:
    """(share of the face that is visible, its height as a share of the picture). The back of a head is not a face."""
    a, rows = bake.actors[c], owner.shape[0] // 3
    q, z = cam.project(a.joints[k, [J["head"]]], i)
    if z[0] < .15:
        return 0.0, 0.0
    size = 2 * dims[c].head * (.5 / np.tan(np.radians(cam.fov[i]) / 2)) / float(z[0])
    y, away = float(a.head[k, 0]), cam.basis(i)[2]
    if np.cos(y) * away[0] + np.sin(y) * away[1] > .62:
        return 0.0, float(size)
    (x, y), r = place(q, cam.aspect, rows)[0], max(1.0, size * rows * .42)
    yy, xx = np.ogrid[:owner.shape[0], :owner.shape[1]]
    disc = (yy - y) ** 2 + (xx - x) ** 2 <= r * r
    t, b, l, rr = frame_of(owner)
    inside = np.zeros(owner.shape, bool)
    inside[t:b, l:rr] = True
    return float((owner[disc & inside] == ids[c]).sum() / max(1, disc.sum())), float(size)


def touch_seen(owner, ids, cam, i: int, p, names, wide: float) -> tuple[float, set[str]]:
    """How well a point of contact is seen: both sides of the touch have to be in the picture right there. Returns the share of the
    small area that belongs to them, and who else is in it."""
    rows = owner.shape[0] // 3
    q, z = cam.project(np.asarray(p)[None], i)
    (x, y), (t, b, l, r) = place(q, cam.aspect, rows)[0], frame_of(owner)
    if z[0] < .15 or not (t <= y < b and l <= x < r):
        return 0.0, set()
    e = int(max(rows / 27, min(rows / 9, wide * .5 / np.tan(np.radians(cam.fov[i]) / 2) / float(z[0]) * rows)))
    x, y = int(x), int(y)
    part = owner[max(t, y - e):min(b, y + e + 1), max(l, x - e):min(r, x + e + 1)]
    got = [float((part == ids[n]).mean()) if n in ids else 0.0 for n in names]
    others = {n for n, v in ids.items() if n not in names and (part == v).mean() > .15}
    return (sum(got) if min(got) >= .06 else 0.0), others


def look(m: Moment, cam, a: int, b: int, bake, dims, exact=None) -> list[dict]:
    """What one shot (frames a..b) shows of an action, one entry per frame of m.frames inside the shot: visible shares, sizes, the
    distance between the touching surfaces, and who is in the way. exact(k, cam, a) gives masks of the drawn shapes."""
    out = []
    for k in m.frames:
        if not a <= k < b:
            continue
        owner, ids, full = exact(k, cam, a) if exact else masks(cam, k - a, bake, dims, k)
        i, seen, order = k - a, {"actor": share(owner, ids, full, m.who)}, []
        seen["actor_clear"], seen["body"] = clear(owner, ids, full, m.who), extent(owner, full, [m.who])
        seen["face"], seen["face_size"] = head_seen(owner, ids, full, cam, i, bake, dims, m.who, k)
        if m.partner:
            seen["partner"], seen["partner_clear"] = share(owner, ids, full, m.partner), clear(owner, ids, full, m.partner)
            seen["partner_face"], seen["partner_face_size"] = head_seen(owner, ids, full, cam, i, bake, dims, m.partner, k)
            seen["pair"] = extent(owner, full, [m.who, m.partner])
            if m.what == "hug":                                  # two bodies in each other's arms cover one another, so together they are the bodies of the picture; the faces are still measured one by one
                both = full[m.who] | full[m.partner]
                t, bt, l, r = frame_of(owner)
                if min(seen["actor"], seen["partner"]) > .15:
                    seen["actor"] = seen["partner"] = float(np.isin(owner[t:bt, l:r], [ids[m.who], ids[m.partner]]).sum() / both.sum())
        near = set()
        if m.prop:
            seen["prop"], seen["prop_clear"], seen["prop_size"] = share(owner, ids, full, m.prop), clear(owner, ids, full, m.prop), extent(owner, full, [m.prop])
        if m.prop and bake.props[m.prop]["gone"][k] < 1:
            hold = [m.who, *([m.partner] if m.partner and m.what == "give" else [])]
            r = bake.sizes.get(m.prop, .15)
            part = []
            for c in hold:
                spots = touches_prop(bake, dims, c, m.prop, k)   # one real touch that can be seen is enough; a hidden second hand takes nothing away
                v, who = max((touch_seen(owner, ids, cam, i, p, (c, m.prop), max(dims[c].limb * 2.4, r * .5)) for p, gap in spots if gap <= reach(dims[c])), key=lambda u: u[0], default=(0.0, set()))
                part.append((v, spots[0][1]))
                near |= who
                order += behind(owner, ids, cam, i, bake, dims, c, m.prop, k)
            seen["contact"], seen["gap"] = min(v for v, _ in part), max(g for _, g in part)
            seen["holder"] = str(bake.props[m.prop]["held"][k])
        elif m.partner and m.what in TOUCHING:
            best = (0.0, set())
            spots = touch_body(bake, dims, m.who, m.partner, k)
            for p, gap in spots:
                if gap <= reach(dims[m.who]):
                    best = max(best, touch_seen(owner, ids, cam, i, p, (m.who, m.partner), dims[m.who].limb * 2.4), key=lambda v: v[0])
            seen["contact"], seen["gap"], near = best[0], spots[0][1], best[1]
        out.append({"frame": k, **{n: round(v, 3) if isinstance(v, float) else v for n, v in seen.items()}, "covered_by": sorted(set(blockers(m, owner, ids, full, bake)) | {n for n in near if n in bake.actors and n not in (m.who, m.partner)}),
                    **({"order": order} if order else {})})
    return out


def behind(owner, ids, cam, i: int, bake, dims, c: str, prop: str, k: int) -> list[str]:
    """Compares the drawing order with the solved pose: a hand that is clearly nearer than the object must not vanish behind it."""
    out, rows = [], owner.shape[0] // 3
    if dims[c].hands != "hands":
        return out
    z0, r = float(cam.project(np.asarray(bake.props[prop]["pos"][k])[None], i)[1][0]), bake.sizes.get(prop, .15)
    for side in "lr":
        p = bake.actors[c].joints[k, [J[f"{side}_hand"]]]
        q, z = cam.project(p, i)
        x, y = (int(v) for v in place(q, cam.aspect, rows)[0])
        if z[0] < z0 - .6 * r and 0 <= y < owner.shape[0] and 0 <= x < owner.shape[1] and np.linalg.norm(p[0] - bake.props[prop]["pos"][k]) < r * 2 and owner[y, x] == ids.get(prop, -1):
            out.append(f"{side}_hand")
    return out


def lacking(s: dict, phase: Phase, kind: str, own: bool = False) -> list[dict]:
    """What a frame is short of for one phase: {part, why, value, least}. kind is the type of the shot; own: the user framed it."""
    need, out = list(phase.needs), []
    if kind in DETAILS and phase.detail:                         # a close shot of the touch proves the touch, not that both people were seen
        need = [n for n in need if n in ("prop", "contact")]

    def short(part, why, value, least):
        out.append({"part": part, "why": why, "value": value, "least": least})
    for n in need:
        v = s.get(n)
        if v is None:
            short(n, "not measured", None, LEAST[n])
        elif n == "prop" and kind in DETAILS and s.get("prop_clear", 0) >= .6 and v >= .15:
            pass                                                 # cropped on purpose, and nobody stands in front of it
        elif v < LEAST[n]:
            free = s.get(f"{n}_clear")
            short(n, "apart" if n == "contact" and s.get("gap") is not None and v == 0 and s["gap"] > .12 else "covered" if n in ("contact", "face", "partner_face") or (free is not None and free < .6) else "outside the picture", v, LEAST[n])
    if phase.gives_to and s.get("holder") != phase.gives_to:
        short("holder", "not handed over" if "holder" in s else "not measured", s.get("holder"), phase.gives_to)
    if not own and kind not in DETAILS:
        for n, least, name in (("pair", phase.pair, "pair"), ("body", phase.body if not phase.pair else 0, "actor"), ("face_size", phase.face, "face"), ("partner_face_size", phase.face, "partner_face")):
            if least and s.get(n) is not None and s[n] < least:
                short(name, "too small", s[n], least)
    return out


def depth(lack: list[dict]) -> float:
    """0..1: how far a frame is from being good enough."""
    return max((1 - q["value"] / q["least"] if isinstance(q["value"], (int, float)) else 1.0 for q in lack), default=0.0)


def plain(m: Moment, fps: float) -> list[Phase]:
    """A moment without phases of its own: each of its frames is one, and asks for everybody and everything that takes part."""
    need = ("actor", *(["partner"] if m.partner else []), *(["prop"] if m.prop else []), *(["contact"] if m.what in TOUCHING else []), *(["face", "partner_face"] if m.what == "hug" else []))
    return [Phase(f"moment {i + 1}", (k - .1) / fps, (k + .1) / fps, need, bool(m.prop)) for i, k in enumerate(m.frames)]


def evaluate(m: Moment, items: list[dict], bake, dims, exact=None, thin: bool = False, own: bool = False, only=None) -> list[dict]:
    """The one judge of actions. For each phase: when it is, which shots are on screen, how many frames in a row show it, and what is
    missing. thin looks at three frames of a phase, for planning; otherwise at every one. With exact masks the clearest stretch is
    measured on the drawn shapes, and if that is not enough every frame is."""
    out = []
    for ph in m.phases or plain(m, bake.fps):
        if only and not only(ph):
            continue
        fr, need = list(ph.frames(bake.fps, bake.n)), ph.need(bake.fps, bake.n)
        if thin and len(fr) > 3:
            pick = [fr[1], fr[len(fr) // 2], fr[-2]]
            rows, runs = watch(m, ph, pick, items, bake, dims, None, own)
            shown = max(runs, default=0) >= min(2 if need <= .6 * len(fr) else 3, len(pick))
        else:
            rows, runs = watch(m, ph, fr, items, bake, dims, None, own)
            shown = max(runs, default=0) >= need
            if exact:
                good = [r[0]["frame"] for r in rows if not r[1]] or [r[0].get("frame", fr[0]) for r in rows]
                mid = good[len(good) // 2] if good else fr[len(fr) // 2]
                i = max(0, min(len(fr) - need, fr.index(mid) - need // 2))
                few, runs = watch(m, ph, fr[i:i + need], items, bake, dims, exact, own)
                shown = max(runs, default=0) >= need
                rows = few if shown else rows
                if not shown and len(fr) > need:
                    rows, runs = watch(m, ph, fr, items, bake, dims, exact, own)
                    shown = max(runs, default=0) >= need
        bad = [q for q in rows if q[1]]
        w = max(bad, key=lambda q: depth(q[1])) if bad else None
        mid = rows[len(rows) // 2] if rows else None
        out.append({"phase": ph.name, "must": ph.must, "needs": list(ph.needs), "from": round(fr[0] / bake.fps, 3), "to": round((fr[-1] + 1) / bake.fps, 3), "frames": [fr[0], fr[-1]], "frames_needed": need, "frames_seen": max(runs, default=0),
                    "shots": [it["shot"].id for it in items if any(it["a"] <= k < it["b"] for k in fr)], "shown": bool(shown), "detail": ph.detail,
                    "missing": [] if shown else w[1] if w else [{"part": "phase", "why": "no shot is on screen", "value": None, "least": None}],
                    **({"worst": {**w[0], "seconds": round(w[0].get("frame", fr[0]) / bake.fps, 3), "shot": w[2]}} if w else {}), **({"middle": mid[0]} if mid else {}),
                    "depth": 0.0 if shown else depth(w[1]) if w else 1.0, "blockers": sorted({c for q in bad for c in q[0].get("covered_by", [])}) if not shown else []})
    return out


def watch(m: Moment, ph: Phase, frames: list[int], items: list[dict], bake, dims, exact, own: bool) -> tuple[list[tuple[dict, list[dict], str]], list[int]]:
    """(what each frame shows, what it lacks, its shot) and the good frames in a row of every shot. A cut starts the count again."""
    rows, runs = [], []
    for it in items:
        here = [k for k in frames if it["a"] <= k < it["b"]]
        if not here:
            continue
        args = (replace(m, frames=here), it["cam"], it["a"], it["b"], bake, dims)
        got = [s for s in (look(*args, exact=exact) if exact else look(*args)) if s.get("frame", here[0]) in here]
        run = best = total = 0
        for s in got:
            lack = lacking(s, ph, it["shot"].type, own)
            rows.append((s, lack, it["shot"].id))
            run = 0 if lack else run + 1
            best, total = max(best, run), total + (not lack)
        runs.append(total if ph.impact else best)                # one frame of impact may be carried by the poses on either side of it
    return rows, runs


def tell(rows: list[dict]) -> str:
    """What is wrong with a phase, in plain words."""
    r = rows[0]
    q = max(r["missing"], key=lambda v: depth([v]))
    at = f" at {r['worst']['seconds']:.1f}s" if "worst" in r else f" at {r['from']:.1f}s"
    if q["part"] == "phase":
        return f"no shot shows it{at}"
    if q["part"] == "holder":
        return f"the object has not changed hands{at}"
    if isinstance(q["value"], (int, float)):
        much = f"{q['value'] * 100:.0f}%"
        return f"{WORDS.get(q['part'], 'both people together' if q['part'] == 'pair' else q['part'])} " + (f"fill{'' if q['part'] == 'pair' else 's'} only {much} of the picture's height" if q["why"] == "too small" else f"is {q['why']}" if q["why"] == "apart" else f"is {q['why']}, {much} visible") + at
    return f"{WORDS.get(q['part'], q['part'])} was {q['why']}{at}"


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


def crowded(s: dict) -> bool:
    """Seen well enough to be understood, and still a bystander stands in the picture of it."""
    return bool(s["covered_by"]) and (s["actor"] < .62 or s.get("prop", 1) < .62)


def check_action(shot, cam, bake, a: int, b: int, dims, own: bool = False) -> list[dict]:
    """The shot that was made for a beat must show the phases that happen while it is on screen. A shot of somebody who watches is not
    asked for them, and a detail is only asked for what a detail can prove; the finished cut (coverage) asks for all of them."""
    if shot.type == "reaction" or not hasattr(cam, "eye"):
        return []
    out = []
    for m in moments(bake, dims):
        if m.beat != shot.start_beat or shot.subject not in (None, m.who, m.partner):
            continue
        here = lambda p: p.must and len([k for k in p.frames(bake.fps, bake.n) if a <= k < b]) >= p.need(bake.fps, bake.n) and (p.detail or shot.type not in DETAILS)
        bad = [r for r in evaluate(m, [{"shot": shot, "cam": cam, "a": a, "b": b}], bake, dims, thin=True, own=own, only=here) if not r["shown"]]
        if bad:
            w = max(bad, key=lambda r: r["depth"])
            part = max(w["missing"], key=lambda q: depth([q]))
            out.append(issue("action_hidden", "warning", shot.id, f"The {m.what.replace('_', ' ')} is hard to see ({w['phase']}): {tell([w])}", "turn",
                             depth=min(1.0, max(.02, w["depth"])), beat=m.beat, who=m.who, covered_by=w["blockers"], part=part["part"], why=part["why"], phase=w["phase"], t=w.get("worst", {}).get("seconds", w["from"])))
    return out


def exact_masks(scene, chars, bake, look_name: str):
    """Masks from the drawn shapes, each worked out once."""
    from . import idpass
    kept: dict = {}

    def owners(k, cam, a):
        if (id(cam), k) not in kept:
            kept[id(cam), k] = idpass.owners(scene, chars, bake, cam, k, k - a, a, look_name)
        return kept[id(cam), k]
    return owners


def coverage(items: list[dict], bake, dims, scene=None, chars=None, look_name: str = "cartoon", own: bool = False, thin: bool = False) -> list[dict]:
    """For every action of a scene: is each phase that tells it really seen in the finished cut? With scene and chars the drawn shapes
    themselves are measured. own: the user chose these shots, so nobody argues about their size."""
    out, exact = [], exact_masks(scene, chars, bake, look_name) if chars else None
    for m in moments(bake, dims):
        rows = evaluate(m, items, bake, dims, exact, thin, own)
        lost = [r for r in rows if r["must"] and not r["shown"]]
        told = [(r, (None if r["shown"] else r.get("worst")) or r.get("middle") or {}) for r in rows if r["must"]]
        seen = {n: [f[n] for r, f in told if n in r["needs"] and f.get(n) is not None] for n in ("actor", "partner", "prop", "contact")}      # only where the phase asks for it: nobody touches a log after letting go
        out.append({"beat": m.beat, "action": m.what, "who": m.who, "shots": list(dict.fromkeys(s for r in rows for s in r["shots"])), "shown": bool(rows) and not lost, "seen": {n: round(min(v), 2) for n, v in seen.items() if v},
                    "phases": rows, "measured_on": "drawn shapes" if exact else "rough shapes", **({"why": "; ".join(f"{r['phase']}: {tell([r])}" for r in lost)} if lost else {})})
    return out


def in_the_way(bake, items: list[dict], dims, own: bool = False) -> list[dict]:
    """Bystanders that cover an action, worst first."""
    out, all_ = [], moments(bake, dims)
    for it in items:
        for f in check_action(it["shot"], it["cam"], bake, it["a"], it["b"], dims, own):
            q = f["facts"]
            out += [{**f, "facts": {**q, "blocker": c}} for c in q["covered_by"]]
        for m in all_:
            if m.beat == it["shot"].start_beat and it["shot"].type not in ("insert", "reaction"):
                for s in look(m, it["cam"], it["a"], it["b"], bake, dims):
                    if crowded(s):
                        f = issue("action_crowded", "warning", it["shot"].id, f"Somebody stands in the picture of the {m.what}", "turn", depth=.3 * (1 - s["actor"]), beat=m.beat, who=m.who)
                        out += [{**f, "facts": {**f["facts"], "blocker": c}} for c in s["covered_by"]]
        for f in it.get("bad", []):                              # a face that no camera could free
            if f["code"] == "face_hidden" and it["shot"].subject in bake.actors:
                k = (it["a"] + it["b"]) // 2
                who = it["shot"].subject
                owner, ids, _ = masks(it["cam"], k - it["a"], bake, dims, k)
                q, _ = it["cam"].project(bake.actors[who].joints[k, [J["head"]]], k - it["a"])
                x, y = (int(v) for v in place(q, it["cam"].aspect)[0])
                part = owner[max(0, y - 6):y + 7, max(0, x - 6):x + 7]
                out += [{**f, "facts": {"beat": it["shot"].start_beat, "who": who, "depth": .5, "blocker": c}} for c in bake.actors if c != who and part.size and (part == ids[c]).mean() > .1]
    return sorted(out, key=lambda f: -f["facts"]["depth"])


def last_place(bake, c: str, t: float) -> str | None:
    """The walk or run that brought somebody to where they stand at time t."""
    hit = [x for x in bake.timed if x.beat.character == c and x.beat.verb in TRAVEL and not x.way and x.t1 <= t + .1]
    return hit[-1].beat.id if hit else None


__all__ = ["LEAST", "ROWS", "Moment", "body_lines", "check_action", "coverage", "evaluate", "in_the_way", "look", "masks", "moments", "unsupported"]
