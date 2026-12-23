"""Rough pictures of who covers whom, for planning. Bodies are discs and thick lines, tails, wings and long snouts included, painted
from far to near. The finished cut is judged on the drawn shapes themselves (idpass.py); both give the same kind of answer."""
from __future__ import annotations
import math
import cv2
import numpy as np
from .qa_motion import muzzle_points
from .skeleton import J

TOUCH = .3                                                       # m: nearer than this a body is only a patch of colour
ROWS = 108                                                       # height of the masks
CHAINS = (("hips", "chest", "neck", "head"), ("chest", "l_sho", "l_elb", "l_hand"), ("chest", "r_sho", "r_elb", "r_hand"), ("hips", "l_hip", "l_knee", "l_foot"), ("hips", "r_hip", "r_knee", "r_foot"))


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


def place(q, aspect: float, rows: int = ROWS) -> np.ndarray:
    """Points in frame heights from the centre -> elements of a mask with its margin."""
    q = np.atleast_2d(q)
    return np.c_[q[:, 0] * rows + int(rows * aspect) / 2, q[:, 1] * rows + rows / 2] + rows


def strokes(img, cam, i: int, lines, value: int, aspect: float) -> None:
    f = .5 / math.tan(math.radians(cam.fov[i]) / 2)
    for pts, r in lines:
        q, z = cam.project(np.asarray(pts), i)
        if (z < .15).any():
            q, z = q[z >= .15], z[z >= .15]
        if not len(q):
            continue
        px = np.clip(place(q, aspect), -9999, 9999).astype(int)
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
            for c in bake.actors:
                if "by" in tr and f"|{c}|" in tr["by"][k]:           # whoever works on it from this side is drawn over it
                    z = max(z, float(cam.project(bake.actors[c].joints[k, [J["hips"]]], i)[1][0]) + .01)
            if p in bake.boxes:                                      # square corners
                rows_ = [at + np.array([[-.72 * r, 0, h * r], [.72 * r, 0, h * r]]) for h in (-.72, -.24, .24, .72)]
                things.append((z, p, [(q, r * .28) for q in rows_]))
                continue
            things.append((z, p, [(bake.body_of(p, k), r)]))
    owner, ids, full = np.zeros(shape, np.uint8), {}, {}
    for n, (_, name, lines) in enumerate(sorted(things, key=lambda q: -q[0]), 1):
        ids[name] = n
        one = np.zeros(shape, np.uint8)
        strokes(one, cam, i, lines, 1, aspect)
        full[name] = one > 0
        owner[full[name]] = n
    return owner, ids, full


def distance(cam, i: int, bake, dims, c: str, k: int) -> float:
    """How far the lens is from the surface of a body; below zero it is inside."""
    e, least = np.asarray(cam.eye[i], float), math.inf
    for pts, r in body_lines(bake.actors[c], dims[c], k):
        p = np.asarray(pts, float).reshape(-1, 3)
        q = p[1:] - p[:-1] if len(p) > 1 else np.zeros((1, 3))
        p = p[:-1] if len(p) > 1 else p
        t = np.clip(((e - p) * q).sum(1) / np.maximum((q * q).sum(1), 1e-9), 0, 1)[:, None]
        least = min(least, float(np.linalg.norm(p + t * q - e, axis=1).min() - r))
    return least


def in_the_way(cam, i: int, bake, dims, subject: str, k: int) -> float:
    """0..1: how much of the picture is lost to somebody who stands between the lens and the subject. 1 when the lens touches a body."""
    if min(distance(cam, i, bake, dims, c, k) for c in bake.actors) < TOUCH:
        return 1.0
    owner, ids, _ = masks(cam, i, bake, dims, k)
    t, b, l, r = frame_of(owner)
    z = {c: float(cam.project(a.joints[k, [J["hips"]]], i)[1][0]) for c, a in bake.actors.items()}
    return max((float((owner[t:b, l:r] == ids[c]).mean()) for c in z if c != subject and z[c] < z[subject]), default=0.0)


def frame_of(owner) -> tuple[int, int, int, int]:
    """Top, bottom, left and right of the picture inside a mask with its margin."""
    rows = owner.shape[0] // 3
    return rows, 2 * rows, rows, owner.shape[1] - rows


def share(owner, ids, full, name: str) -> float:
    """How much of somebody is inside the frame and in front of the others."""
    if name not in ids or not full[name].any():
        return 0.0
    t, b, l, r = frame_of(owner)
    return float((owner[t:b, l:r] == ids[name]).sum() / full[name].sum())


def clear(owner, ids, full, name: str) -> float:
    """Of the part that is inside the frame: how much of it nobody covers."""
    if name not in ids:
        return 0.0
    t, b, l, r = frame_of(owner)
    inside = full[name][t:b, l:r].sum()
    return float((owner[t:b, l:r] == ids[name]).sum() / inside) if inside else 0.0


def extent(owner, full, names) -> float:
    """Height of these things in the picture as a share of its height; a long flat body counts by its width as a share of the picture's width."""
    t, b, l, r = frame_of(owner)
    m = np.any([full[n] for n in names if n in full], axis=0) if any(n in full for n in names) else np.zeros(owner.shape, bool)
    ys, xs = np.flatnonzero(m.any(axis=1)), np.flatnonzero(m.any(axis=0))
    return max(float(np.ptp(ys) + 1) / (b - t), float(np.ptp(xs) + 1) / (r - l)) if len(ys) else 0.0
