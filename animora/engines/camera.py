"""Virtual cinematographer: turns a shot description into a camera transform for every frame."""
from __future__ import annotations
import math
from dataclasses import dataclass
import numpy as np
from ..schemas import Character, Shot
from .face import smooth
from .skeleton import J, Dims

PAIR = {"hug", "give", "high_five"}                             # moments between two people: they fill about this much of the height
PAIR_FILL, LEAD = .58, .09                                       # LEAD: free room in front of a push, as a share of the picture's width
FOV = {"establishing": 38, "wide": 36, "medium": 32, "two_shot": 32, "close_up": 26, "extreme_close_up": 22, "over_shoulder": 34, "reaction": 27, "insert": 26}   # vertical degrees


@dataclass
class Camera:
    eye: np.ndarray        # n, 3
    look: np.ndarray       # n, 3
    fov: np.ndarray        # n, vertical, degrees
    focus: np.ndarray      # n, focus distance in metres
    dof: float
    aspect: float

    def basis(self, i: int):
        kept = self.__dict__.setdefault("_kept", {})
        now = self.look[i].tobytes() + self.eye[i].tobytes()      # a camera that has been moved is worked out again
        if i not in kept or kept[i][3] != now:
            f = self.look[i] - self.eye[i]
            f = f / np.linalg.norm(f)
            r = np.array([f[1], -f[0], 0.0])                       # f x up
            r = r / np.linalg.norm(r)
            kept[i] = r, np.array([r[1] * f[2], -r[0] * f[2], r[0] * f[1] - r[1] * f[0]]), f, now
        return kept[i][:3]

    def project(self, p: np.ndarray, i: int):
        """World points -> (x right, y down) in frame heights from the centre, and depth."""
        r, u, f = self.basis(i)
        q = np.atleast_2d(p) - self.eye[i]
        z = q @ f
        k = .5 / math.tan(math.radians(self.fov[i]) / 2)
        zz = np.maximum(z, .05)
        return np.c_[q @ r / zz * k, -(q @ u) / zz * k], z


def plan(shot: Shot, bake, chars: dict[str, Character], a: int, b: int, aspect: float, widen: float = 1.0) -> Camera:
    """Frames a..b (exclusive) of the scene bake."""
    n = max(1, b - a)
    ids = list(bake.actors)
    subj = shot.subject if shot.subject in bake.actors else ids[0]
    D = {c: Dims(chars[c]) for c in ids}
    seg = {c: bake.actors[c].joints[a:b] for c in ids}
    if n and len(seg[subj]) < n:
        n = len(seg[subj])
    t = np.arange(n) / bake.fps
    u = np.linspace(0, 1, n)
    ease = u * u * (3 - 2 * u)
    fov = shot.lens or FOV[shot.type]
    head = seg[subj][:, J["head"]]
    d = D[subj]
    group = shot.type in ("establishing", "wide", "two_shot")
    moving = np.ptp(seg[subj][:, J["hips"], 0]) > .8 if n > 1 else False
    if shot.type == "insert":
        centre, k = insert_target(shot, bake, subj, d, a, b, n)
        look, size = centre, np.full(n, k)
    elif group:
        who = [c for c in shot.group if c in bake.actors] or ids
        who = who if subj in who else [subj, *who]
        box = [extent(bake.actors[c], D[c], a, b) for c in who]
        lo, hi, top = np.min([q[0] for q in box], axis=0), np.max([q[1] for q in box], axis=0), np.max([q[2] for q in box], axis=0)
        x = next((q for q in bake.timed if q.beat.id == shot.start_beat), None)
        pair = x is not None and shot.type == "two_shot" and x.beat.verb in PAIR
        for p in bake.props.values():
            if pair and not np.isin(p["held"][a:b], who).any():
                continue
            f = np.asarray(p["pos"][a:b])
            near = (np.abs(f[:, 0] - (lo + hi) / 2) < (4 if len(who) == len(ids) else (hi - lo) / 2 + .7)) & (f[:, 2] < top + 2.5)
            lo, hi = np.where(near, np.minimum(lo, f[:, 0] - .3), lo), np.where(near, np.maximum(hi, f[:, 0] + .3), hi)
            top = np.maximum(top, np.where(near, f[:, 2] + .3, 0))
        y = np.mean([seg[c][:, J["hips"], 1] for c in who], axis=0)
        if pair:                                       # comes nearer together with them, then rests on the two; a tail that sways does not move the camera
            m = np.stack([lo, hi, top, y], axis=1)
            lo, hi, top, y = smooth(np.concatenate([np.repeat(m[:1], 12, axis=0), m, np.repeat(m[-1:], 12, axis=0)]), bake.fps * .8)[12:-12].T
        elif shot.move != "track":                     # one steady frame that holds everything that happens
            lo, hi, top = np.full(n, lo.min()), np.full(n, hi.max()), np.full(n, top.max())
            y = np.full(n, y.mean())
        room = {"establishing": 1.38, "wide": 1.14, "two_shot": 1.04}[shot.type]
        tall = top * room * (1.12 if shot.type != "two_shot" else 1.0)
        size = np.maximum(tall, (hi - lo) * room * 1.06 / aspect)
        look = np.c_[(lo + hi) / 2, y, np.maximum(top * .5, size * (.40 if shot.type != "establishing" else .36))]
        if pair:
            crown = np.max([(seg[c][:, J["head"], 2] + D[c].head * 1.1).max() for c in who])
            size = np.maximum(crown / PAIR_FILL, (hi - lo - 1.4 * max(D[c].head for c in who)) * 1.04 / aspect)      # near enough to read hands and faces on a phone
            look[:, 2] = crown * .5 + size * .05
        elif x is not None and x.haul and shot.type != "establishing":      # open space where the load is going
            look[:, 0] += x.haul.dir[0] * size * aspect * LEAD
            size = size * (1 + LEAD)
    else:
        k = {"medium": max(d.H * .84, d.head * 4.6), "close_up": d.head * 4.1, "reaction": d.head * 4.7, "extreme_close_up": d.head * 2.15, "over_shoulder": d.head * 5.2}[shot.type]
        size = np.full(n, k)
        look = head.copy()
        # headroom: the eyes sit on the upper third
        look[:, 2] -= size * {"medium": .15, "close_up": -.02, "reaction": .02, "extreme_close_up": .0, "over_shoulder": .08}[shot.type] - (d.head * .35 if shot.type == "medium" else 0)
        # looking room, on the side the character faces
        fx = np.cos(bake.actors[subj].head[a:b, 0])
        look[:, 0] += smooth((fx * size * .10 * min(aspect, 1.2))[:, None], bake.fps * .5)[:, 0]
        if aspect < 1:
            size = np.maximum(size, d.head * 2.7 / aspect)
        if shot.type == "medium":
            size, look = with_heads(size, look, seg, D, subj, aspect)
        if not moving and shot.move != "track":
            look[:] = np.median(look, axis=0) * .8 + smooth(look, bake.fps * .6) * .2
        else:
            size = size * 1.12
    look = smooth(look, bake.fps * (.22 if moving or shot.move == "track" else .5))
    size = smooth(size[:, None], bake.fps * .4)[:, 0] * widen
    az, el = np.full(n, math.radians(shot.azimuth)), np.full(n, {"eye": .05, "low": -.02, "high": .42}[shot.height])
    if group and shot.height == "eye":
        el += .07
    m = shot.move
    if m == "push_in":
        size = size * (1.14 - .22 * ease)
    elif m == "pull_out":
        size = size * (.92 + .26 * ease)
    elif m == "crane_down":
        el += .34 * (1 - ease)
        size = size * (1.22 - .22 * ease)
    elif m == "dolly":                                # the camera slides sideways; near and far things move apart
        az += math.radians(9) * (ease - .5) * (1 if shot.azimuth >= 0 else -1)
        size = size * (1.04 - .08 * ease)
    elif m == "crane_up":
        el += .02 + .30 * ease
        size = size * (1 + .10 * ease)
    elif m == "orbit":
        az += math.radians(26) * (ease - .5)
    elif m == "pan":
        look[:, 0] += size * aspect * .22 * (ease - .5)
    elif m == "tilt":
        look[:, 2] += size * .30 * (.5 - ease)
    dist = size / 2 / math.tan(math.radians(fov) / 2)
    if shot.type == "over_shoulder" and len(ids) > 1:
        o = next((c for c in shot.group if c != subj and c in ids), None) or min((c for c in ids if c != subj), key=lambda c: np.linalg.norm(seg[c][0, 0] - seg[subj][0, 0]))
        away = seg[o][:, J["head"], :2].mean(0) - head[:, :2].mean(0)
        turn = math.atan2(away[0], -min(away[1], -.35))
        limit = math.radians(max(20, abs(shot.azimuth))) if shot.azimuth else .95
        az[:] = np.clip(turn, -limit, limit)
        dist = np.maximum(dist, np.linalg.norm(away) + 1.1 + D[o].half)
    direction = np.c_[np.sin(az) * np.cos(el), -np.cos(az) * np.cos(el), np.sin(el)]
    eye = look + direction * dist[:, None]
    if shot.height == "low":
        eye[:, 2] = np.minimum(eye[:, 2], np.maximum(.16, look[:, 2] * .30))
    eye[:, 2] = np.maximum(eye[:, 2], .14)
    if m == "shake":
        q = np.exp(-t * 2.2) * d.H * .045                             # slower than the frame rate, or it reads as a broken picture
        look += np.c_[np.sin(t * 23) * q, 0 * q, np.sin(t * 29 + 1) * q]
    focus = np.linalg.norm(head - eye, axis=1)
    if m == "rack_focus" and len(ids) > 1:
        o = next(c for c in ids if c != subj)
        focus = np.linalg.norm(seg[o][:, J["head"]] - eye, axis=1) * (1 - ease) + focus * ease
    fw = np.full(n, float(fov))
    return Camera(eye, look, fw, focus, shot.depth_of_field, aspect)


def with_heads(size, look, seg, D, subj, aspect):
    """Somebody who stands beside the subject is shown with a head or not at all. A giant is left cut: making room for one would lose the subject."""
    s, x, z = (float(np.median(q)) for q in (size, look[:, 0], look[:, 2]))
    top, floor = z + s / 2, z - s / 2
    need = top
    for c, q in seg.items():
        h = np.median(q[:, J["head"]], axis=0)
        crown = float(h[2]) + D[c].head * 1.25
        if c != subj and abs(float(h[0]) - x) < s * aspect * .42 and crown > top and float(q[:, J["hips"], 2].mean()) < top:
            need = max(need, crown)
    grow = (need - floor) / s
    if not 1.02 < grow < 1.6:
        return size, look
    return size * grow, look + [0, 0, s * (grow - 1) / 2]


def whole(act, i: int) -> np.ndarray:
    """Every known point of a body in one frame, back and tail included."""
    return np.concatenate([act.joints[i]] + [np.asarray(q)[i].reshape(-1, 3) for q in (act.x_spine, act.x_tail, act.x_neckline) if q is not None])


def extent(act, d, a: int, b: int):
    """Left, right and top of a whole body, tail, neck and wings included."""
    P = [act.joints[a:b]] + [np.asarray(q)[a:b].reshape(b - a, -1, 3) for q in (act.x_spine, act.x_tail, act.x_neckline) if q is not None]
    P = np.concatenate([q[:len(P[0])] for q in P], axis=1)
    m = d.head * 1.3
    return P[:, :, 0].min(axis=1) - m, P[:, :, 0].max(axis=1) + m, np.maximum(P[:, J["head"], 2] + d.head * 1.9, P[:, :, 2].max(axis=1) + d.head * .5)


def insert_target(shot, bake, subj, d, a, b, n):
    """Centre and height of a detail shot: the object of this beat and what touches it."""
    x = next((q for q in bake.timed if q.beat.id == shot.start_beat), None)
    pid = x and (x.prop or (x.beat.target if x.beat.target in bake.props else None)) or next((p for p, q in bake.props.items() if (q["held"][a:b] == subj).any()), None)
    act = bake.actors[subj]
    if pid is None:
        return smooth(act.joints[a:b, J["head"]].copy(), 6)[:n], d.head * 4.5
    q = np.asarray(bake.props[pid]["pos"][a:b])[:n]
    if x is not None and x.haul:                                 # the touch in the middle, with the whole head, the load and some way ahead
        head, r = act.joints[a:b, J["head"]][:n], bake.sizes.get(pid, .15)
        c = q * .5 + head * .5 + np.array([x.haul.dir[0], x.haul.dir[1], 0]) * r * .4
        return smooth(c, bake.fps * .3), max(d.head * 3.6, float(np.quantile(np.minimum(np.linalg.norm(head - q, axis=1), d.H), .7)) * 1.3 + 2.4 * r + d.head * 1.6)
    hand = np.where((np.linalg.norm(act.joints[a:b, J["l_hand"]][:n] - q, axis=1) < np.linalg.norm(act.joints[a:b, J["r_hand"]][:n] - q, axis=1))[:, None], act.joints[a:b, J["l_hand"]][:n], act.joints[a:b, J["r_hand"]][:n])
    tip = hand if d.hands == "hands" else act.joints[a:b, J["head"]][:n]
    away = np.linalg.norm(tip - q, axis=1)[:, None]
    c = np.where(away < d.H, q * .65 + tip * .35, q)
    r = 2.2 * float(np.quantile(np.minimum(away, d.H), .7)) + 3.0 * bake.sizes.get(pid, .15)
    return smooth(c, bake.fps * .3), max(d.head * 3.0, r + .35)


def visible_fraction(cam: Camera, pts: np.ndarray) -> float:
    """Share of frames in which every given point (n, k, 3) is inside the frame."""
    ok = 0
    for i in range(len(cam.eye)):
        xy, z = cam.project(pts[i], i)
        ok += bool((np.abs(xy[:, 1]) < .5).all() and (np.abs(xy[:, 0]) < .5 * cam.aspect).all() and (z > 0).all())
    return ok / max(1, len(cam.eye))
