"""Drawn figures: how a cartoonist shapes the bodies of the 2D films. It reads the same joints as every other renderer
(so no motion changes) but gives each build its own silhouette: trunks with a chest and a waist, limbs that grow out of
the body and taper, muzzles that belong to the face. The 3D bodies in anatomy.py are not touched."""
from __future__ import annotations
import math
import numpy as np
from . import anatomy as A
from .anatomy import UP, Part, ball, cross, curve, grid, tube
from .skeleton import J, Dims, unit

# Half thickness along the body, from rump to breast, and how far the line sags (+ = up), both in girths.
TRUNKS = {
    "slim": ((.62, .92, .82, .70, .74, .92, 1.04, .74), (.02, .02, .06, .10, .04, -.06, -.12, -.06)),
    "athletic": ((.70, 1.06, .96, .82, .86, 1.06, 1.16, .84), (.02, .04, .02, .04, .00, -.04, -.02, -.04)),
    "barrel": ((.78, 1.10, 1.20, 1.24, 1.20, 1.08, .98, .70), (.06, .02, -.05, -.10, -.10, -.06, .00, .02)),
    "pear": ((.78, 1.14, 1.16, 1.04, .94, .86, .82, .62), (.02, -.02, -.05, -.04, .00, .00, .00, .00)),
    "round": ((.84, 1.14, 1.22, 1.22, 1.16, 1.08, 1.00, .76), (.02, .00, -.04, -.06, -.06, -.04, .00, .00)),
}
# Haunch and shoulder in girths; joints, ankles and paws in limb widths.
LEGS = {"slim": (.78, .56, 1.0), "athletic": (.96, .78, 1.12), "barrel": (.74, .58, 1.0), "pear": (.86, .56, 1.0), "round": (.76, .58, 1.0)}
HEAVY = {"lion": 1.14, "tiger": 1.10, "leopard": 1.04, "wolf": 1.04}


def shapes(ch, act, i: int) -> list:
    """The parts of a body as they are drawn in 2D. Names, groups and colours match anatomy.body_parts."""
    d, a = Dims(ch), ch.appearance
    fwd = np.array([math.cos(act.yaw[i]), math.sin(act.yaw[i]), 0])
    left = np.array([-fwd[1], fwd[0], 0])
    g = d.girth / math.sqrt(float(act.squash[i]))
    old = A.body_parts(ch, act, i)
    kind = "quad" if d.family == "quad" else "snake" if d.family == "snake" else "dino" if d.lean > .8 else "bird" if d.spec.wings else "upright"
    new = {"quad": quad, "snake": snake, "dino": dino, "bird": bird, "upright": upright}[kind](ch, d, act, i, fwd, left, g, old)
    mine = {p.name for p in new}
    drop = {"neck", "throat", "belly", "sock0", "sock1", "sock2", "sock3"} | ({"wingbone0", "wingbone1", "wing0", "wing1"} if kind == "bird" else set())
    keep = [p for p in old if p.name not in mine and p.name not in drop and not (isinstance(p, A.Mark) and p.on == "trunk")
            and not p.name.startswith(("finger", "thumb", "palm")) or p.name.startswith(("finger",)) and kind == "dino"]
    trunk = next(p for p in new if p.name == "trunk")
    coat = []
    if a.pattern != "none":
        u = (.12, .55) if kind == "dino" else (.10, .86)
        coat = A.paint(trunk, a.pattern, A.seed_of(ch), u0=u[0], u1=u[1])
        if a.pattern == "stripes" and kind == "quad":                          # a few short stripes tie the haunches to the back
            for p in new:
                if p.name in ("leg0", "leg1"):
                    coat += [m for m in A.paint(p, "stripes", A.seed_of(ch) + 1, u0=.10, u1=.46)[::3]]
    return [*new, *keep, *coat]


def quad(ch, d, act, i, fwd, left, g, old) -> list:
    a, sp = ch.appearance, act.x_spine[i]
    k = HEAVY.get(a.species, 1.0)
    aim = unit(sp[-1] - sp[0])
    up = cross(aim, left)
    r, sag = (np.array(v) * g for v in TRUNKS[a.build])
    r[4:] *= k
    line = np.array([sp[0] - aim * g * .62, sp[0], sp[1], sp[2], sp[3], sp[4], sp[5] + aim * g * .10, sp[6] + aim * g * .45]) + np.outer(sag, up)
    neck, hd = act.x_neckline[i], act.joints[i, J["head"]]
    out = []
    if a.tail == "heavy":                                                     # tail, back and neck are one line on reptiles
        tp = act.x_tail[i][::-1]
        out.append(tube("trunk", [*tp, *line[1:]], [g * .04, g * .20, g * .40, g * .62, *r[1:]], "fur", 30, .95, .92, up=up))
    else:
        out.append(tube("trunk", line, r, "fur", 26, .84, 1.0, up=up))
    # the neck rises out of the shoulders instead of being pushed into them
    top = min(d.head * .78, g * .92)
    out.append(tube("neck", [sp[4], sp[6] + up * g * .06, neck[1], neck[3], hd - unit(hd - neck[-1]) * d.head * .15], [g * .80, g * .98 * k, max(top, g * .76), top * .98, top * .92], "fur", 18, .86, 1.0, up=-fwd * .3 + UP, ends=(1, 0)))
    low = [line[1] - up * g * .74, *[line[q] - up * r[q] * .72 for q in (2, 3, 4, 5)], line[6] - up * g * .52 + aim * g * .34, sp[6] + aim * g * .92 + up * g * .06, neck[2] + fwd * top * .72 - UP * top * .10, neck[4] + fwd * top * .62 - UP * top * .16]
    bib = {"slim": 1.0, "athletic": .84}.get(a.build, .92)
    out.append(tube("belly", low, np.array([.14, .36, .42, .44, .48, .62 * bib, .66 * bib, .52 * bib, .52 * bib]) * np.r_[np.full(7, g), top, top], "belly", 28, .95, .80, up=up, on="trunk"))
    haunch, shoulder, foot = LEGS[a.build]
    hoof = a.species in A.HOOF
    lb = d.limb * (1.05 if k > 1 else 1.0)
    for f in range(4):
        L, front, name = act.x_legs[i, f], f >= 2, f"leg{f}"
        big = (shoulder if front else haunch) * g * k * .82
        root = L[0] + up * g * (.18 if front else .16) + aim * g * (-.02 if front else .10)
        joint = L[1] + (L[1] - (L[0] + L[2]) / 2) * .10
        rad = [big, big * (.80 if front else .84), max(lb * 1.18, big * (.46 if front else .54)), lb * 1.02, lb * .98]
        pts = [root, root + (joint - root) * .48, joint, L[2], L[3]]
        out.append(tube(name, pts, rad, "fur", 18, .86, 1.0, group=name, up=fwd, ends=(1, .5)))
        if a.species in ("fox", "wolf") or a.pattern == "bands":
            out.append(tube(f"sock{f}", [L[2] + (L[1] - L[2]) * .22, L[2], L[3]], np.array([.30, 1.25, 1.35]) * lb, "pattern", 9, group=name, up=fwd, ends=(.9, .3), on=name))
        pitch = -.8 * (float(act.foot_pitch[i, f]) if act.foot_pitch.shape[1] > f else 0.0)
        size = np.array((1.22, 1.12, .92) if hoof else (1.75, 1.32, .92)) * foot * (1.12 if k > 1 else 1)
        out.append(A.paw(f"paw{f}", L[3], d, fwd, left, pitch, name, "hoof" if hoof else "pattern" if a.species == "fox" else "fur", tuple(size)))
    return out


def snake(ch, d, act, i, fwd, left, g, old) -> list:
    """One taper from neck to tail tip, thickest behind the middle of the raised part."""
    t0, b0 = next(p for p in old if p.name == "trunk"), next(p for p in old if p.name == "belly")
    n = len(t0.path)
    # round the bends: a snake has no corners
    path = t0.path.copy()
    for _ in range(3):
        path[1:-1] = path[1:-1] * .5 + (path[:-2] + path[2:]) * .25
    u = grid(n)
    prof = np.interp(u, [0, .10, .34, .62, .80, .92, 1], [.05, .30, .78, 1.10, 1.06, .84, .74]) * g
    prof = np.convolve(np.pad(prof, 2, "edge"), np.ones(5) / 5, "valid")
    trunk = Part("trunk", path, np.c_[prof * 1.05, prof], "fur", up=t0.up)
    return [trunk, Part("belly", path - t0.up * prof[:, None] * .66, np.c_[prof * .80, prof * .56], "belly", up=t0.up, on="trunk")]


def dino(ch, d, act, i, fwd, left, g, old) -> list:
    j = act.joints[i]
    hips, chest, neck, nl, hd = j[J["hips"]], j[J["chest"]], j[J["neck"]], act.x_neckline[i], j[J["head"]]
    axis = unit(neck - hips)
    up, tp = cross(axis, left), act.x_tail[i][::-1]
    pts = np.asarray([*tp, hips + up * g * .02, (hips + chest) / 2 + up * g * .06, chest, *nl[1:], nl[-1] + (hd - nl[-1]) * .5])
    # the tail balances the body: thick where it leaves the hips, then an even taper
    rad = np.array([g * .05, *(g * np.linspace(.13, .90, len(tp) - 1) ** 1.05), g * 1.08, g * 1.02, g * .90, *np.linspace(g * .74, d.head * .70, len(nl) - 1), d.head * .66])
    s, n = np.r_[0, np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))], 44
    r = np.interp(grid(n) * s[-1], s, rad)
    r = np.convolve(np.pad(r, 3, "edge"), np.hanning(9)[1:-1] / np.hanning(9)[1:-1].sum(), "valid") * A.caps(n, 1, 0)
    trunk = Part("trunk", curve(pts, n), np.c_[r * .86, r], "fur", up=up * .6 + UP * .4)
    low = [tp[-4] - UP * g * .34, tp[-2] - UP * g * .62, hips - up * g * .62, (hips + chest) / 2 - up * g * .60, chest - up * g * .52, *(nl[1:] + fwd * d.head * .34 - UP * d.head * .18)]
    out = [trunk, tube("belly", low, [g * .08, g * .34, g * .62, g * .60, g * .56, g * .50, *([d.head * .46] * (len(nl) - 2))], "belly", 26, .84, .86, up=up, on="trunk")]
    for h in range(2):
        L = act.x_legs[i, h]
        big = g * .98
        root = L[0] + up * g * .16 - axis * g * .04
        out.append(tube(f"leg{h}", [root, root + (L[1] - root) * .5, L[1], L[2], L[3]], [big, big * .88, big * .52, d.limb * 1.08, d.limb * 1.12], "fur", 18, .84, 1.0, group=f"leg{h}", up=fwd, ends=(1, .5)))
        for p in old:
            if p.name.startswith(f"toe{h}"):
                p.r = p.r * 1.12
    return out


def bird(ch, d, act, i, fwd, left, g, old) -> list:
    """An egg with a head on top, and wings made of feathers that fan open."""
    a, j = ch.appearance, act.joints[i]
    hips, chest, neck, hd = (j[J[q]] for q in ("hips", "chest", "neck", "head"))
    axis = unit(neck - hips)
    up = cross(axis, left)
    top = d.head * .90
    path = [hips - axis * g * .92 + up * g * .10, hips - up * g * .02, (hips + chest) / 2 - up * g * .06, chest - up * g * .04, neck, hd - axis * d.head * .10]
    rad = [g * .42, g * .98, g * 1.18, g * 1.10, top * .96, top * .92]
    out = [tube("trunk", path, rad, "fur", 24, .98, 1.0, up=up, ends=(1, 0)),
           tube("belly", [q - up * g * .34 + fwd * g * .06 for q in path[1:5]], [g * .46, g * .84, g * .82, d.head * .52], "belly", 16, .86, .90, up=up, on="trunk")]
    for h, s in enumerate((1, -1)):
        w = act.x_wings[i, h]
        lead = curve(w, 12)
        span = float(np.linalg.norm(w[-1] - w[0]))
        opened = float(np.clip(abs(float((w[-1] - w[0]) @ left)) / max(1e-6, span) * 1.4 - .3, 0, 1))
        along = unit(w[-1] - w[0])
        back = unit(-fwd * (.45 + .55 * opened) - UP * (1.05 - .55 * opened))
        n = 6
        for q in range(n):                                                    # long feathers at the hand, short ones at the shoulder
            u = (q + .6) / n
            base = lead[int(round(u * 9)) + 1]
            way = unit(back * (1.10 - .62 * u) + along * (.25 + .75 * u))
            long = d.H * (.15 + .13 * u + (.10 * u) * opened)
            tip = base + way * long
            out.append(tube(f"feather{h}{q}", [base, base + way * long * .5, tip], np.array([.034, .046, .020]) * d.H, "pattern", 8, 1.0, .42, group=f"wing{h}", up=left * s, line=1.0))
        out.append(tube(f"wingbone{h}", [lead[0] - along * g * .05, *lead[2:-1:3], lead[-1]], np.array([.066, .060, .046, .034, .018]) * d.H, "fur", 14, 1.0, .62, group=f"wing{h}", up=left * s))
    return out


def upright(ch, d, act, i, fwd, left, g, old) -> list:
    """People, and animals on two legs: a ribcage over a waist over a pelvis, joined by a line of shoulders."""
    j, a = act.joints[i], ch.appearance
    hips, chest, neck, hd = (j[J[q]] for q in ("hips", "chest", "neck", "head"))
    axis = unit(neck - hips)
    f = unit(cross(left, axis))
    human = a.rig == "human"
    dressed = a.clothing in ("shirt", "vest", "dress")
    prof = {"slim": (.70, .98, .80, .98, .84, .44), "athletic": (.72, .96, .86, 1.12, .98, .50), "barrel": (.80, 1.06, 1.14, 1.12, .92, .52), "pear": (.86, 1.18, 1.08, .88, .70, .46), "round": (.90, 1.16, 1.22, 1.10, .82, .50)}[a.build]
    base = [hips - axis * g * .46, hips, hips + (chest - hips) * .50, chest - axis * g * .10, chest + (neck - chest) * .62, neck + axis * g * .04]
    out = [tube("trunk", base, np.array(prof) * g, "cloth2" if human else "fur", 24, 1.0, .78 if human else .90, up=-f)]
    slim = .36 * d.head if human else d.head * .56
    out.append(tube("neck", [chest + axis * g * .1, neck, neck + (hd - neck) * .7], [g * .62, slim, slim * .96], "fur", 10, up=-f))
    if not human:
        out.append(tube("belly", [q + f * g * .26 for q in base[:5]], np.array([.30, .84, .90, .80, .46]) * g, "belly", 18, .84, .88, up=-f, on="trunk"))
    sho = [j[J[f"{s}_sho"]] for s in "lr"]
    mid = (sho[0] + sho[1]) / 2 + axis * d.limb * .35
    out.append(tube("shoulders", [sho[0], mid, sho[1]], np.array([1.28, 1.75, 1.28]) * d.limb, "cloth" if a.clothing in ("shirt", "dress", "vest") else "fur", 12, up=axis))
    for h, s in enumerate("lr"):
        sg = 1 if h == 0 else -1
        L = act.x_legs[i, h]
        thigh = max(2.05 * d.limb, g * (.60 if human else .74))
        rad = [thigh, thigh * .90, max(1.30 * d.limb, thigh * .60), 1.18 * d.limb, .90 * d.limb]
        out.append(tube(f"leg{h}", [L[0] + axis * g * .10, L[0] + (L[1] - L[0]) * .45, L[1], L[1] + (L[3] - L[1]) * .48, L[3]], rad, "cloth2" if human else "fur", 16, group=f"leg{h}", up=fwd, ends=(1, .4)))
        pitch, toe = -float(act.foot_pitch[i, h]), unit(fwd + left * sg * .16)
        out.append(A.paw(f"paw{h}", L[3], d, toe, left, pitch, f"leg{h}", "shoe" if human else "dark", (2.25, 1.22, .92)))
        S, E, W = (j[J[f"{s}_{q}"]] for q in ("sho", "elb", "hand"))
        out.append(tube(f"arm{h}", [S, S + (E - S) * .5, E, E + (W - E) * .5, W], np.array([1.30, 1.18, 1.04, .98, .74]) * d.limb, "fur", 16, group=f"arm{h}", ends=(1, .4)))
        out += hand(d, E, W, fwd, left, sg, h, act, i)
        if a.clothing in ("shirt", "dress") and d.hands == "hands":
            out.append(tube(f"sleeve{h}", [S - unit(E - S) * d.limb * .25, S + (E - S) * .32, S + (E - S) * .66], np.array([1.42, 1.72, 1.86]) * d.limb, "cloth", 10, group=f"arm{h}", ends=(1, .10)))
    if dressed:
        trunk = out[0]
        lo = int(len(trunk.path) * (.36 if a.clothing != "dress" else .30))
        out.append(Part("shirt", trunk.path[lo:], trunk.r[lo:] * 1.03 + d.limb * .10, "cloth", up=trunk.up, group="body"))
    return out


def hand(d, elb, wrist, fwd, left, sg, h, act=None, i: int = 0) -> list:
    """A hand that reads from far away: a soft palm, the fingers as one curved shape with a loose first finger, and a thumb.
    Five finished poses (relaxed, open, support, grip, press) are blended by the weights of the performance. The fingers of a hand
    that holds something close round the thing itself, wherever it is."""
    q = unit(wrist - elb)
    side = unit(cross(q, UP), tuple(fwd))
    palm, r = cross(side, q), d.limb * 1.22
    grp = f"arm{h}"
    t = unit(UP * .75 + q * .45 + fwd * .35)
    # path of the fingers, of the first finger, of the thumb, and the middle of the palm; all in palm sizes from the wrist
    relaxed = [q * .62 + side * .10, q * 1.57 + side * .12, q * 2.17 + side * .10 - palm * .36], [q * .62 - side * .40, q * 1.57 - side * .62, q * 2.04 - side * .72 - palm * .20], [q * .30, q * .45 + t * .85, q * .85 + t * 1.18], q * .62
    poses, w = [relaxed], [1.0]
    if act is not None and act.x_grip is not None:
        g = act.x_grip[i, h]
        w = [max(0.0, 1.0 - float(g.sum())), *(float(v) for v in g)]
        to = act.x_hold[i, h] - wrist
        n = unit(to - q * float(to @ q), tuple(-palm))            # from the hand to the thing, square to the forearm: this is where the palm looks
        o = unit(cross(q, n), tuple(side))
        o = o if float(o @ UP) >= 0 else -o                       # the thumb is on the upper side
        flat = float(np.clip(np.linalg.norm(to) / (2.2 * r) - .35, 0, 1))      # the fingers lie along something big and close right round something thin
        up = unit(UP - q * float(UP @ q) * .6)
        poses += [([q * .62 - o * .08, q * 1.62 - o * .16, q * 2.42 - o * .22 - n * .10], [q * .62 + o * .34, q * 1.60 + o * .66, q * 2.22 + o * .98 - n * .08], [q * .25 + o * .20, q * .55 + o * 1.00, q * .72 + o * 1.62 + n * .10], q * .62),
                  ([q * .62, q * 1.55 - UP * .10, q * 2.20 + UP * .26], [q * .62 + side * .40, q * 1.55 + side * .58, q * 2.10 + side * .62 + UP * .24], [q * .30, q * .62 + UP * .62, q * 1.02 + UP * 1.02], q * .62 - UP * .10),
                  ([q * .62 - o * .10, q * (1.36 + .24 * flat) - o * .12 + n * (.30 - .12 * flat), q * (1.44 + .86 * flat) - o * .16 + n * (1.12 - .62 * flat)], [q * .62 + o * .34, q * (1.30 + .22 * flat) + o * .52 + n * (.26 - .10 * flat), q * (1.42 + .66 * flat) + o * .70 + n * (1.02 - .56 * flat)], [q * .25 + o * .20, q * .62 + o * (.80 + .20 * flat) + n * .30, q * .98 + o * (.70 + .66 * flat) + n * (1.05 - .55 * flat)], q * .55),
                  ([q * .36, q * .52 + up * .92, q * .44 + up * 1.72], [q * .36 + side * .40, q * .52 + side * .62 + up * .86, q * .44 + side * .74 + up * 1.52], [q * .28 - side * .30, q * .46 - side * .84 + up * .22, q * .46 - side * 1.12 + up * .56], q * .34)]
    mix = lambda j: wrist + r * sum(np.array(p[j]) * k for p, k in zip(poses, w))
    f0, f1, th, c = (mix(j) for j in range(4))
    busy = 1 - w[0]
    if busy > .25:                                               # a hand at work shows its fingers, a resting one is a soft mitten
        apart = o * r * .34 * min(1, (busy - .25) / .5)
        return [ball(f"palm{h}", c, np.c_[q, side, palm], (r * 1.02, r * .96, r * .66), "fur", group=grp),
                *(tube(f"finger{h}{j + 2}", f0 + np.outer([.2, .7, 1.0], apart) * s, np.array([.52, .42, .33]) * r, "fur", 8, group=grp, up=palm) for j, s in enumerate((-1.5, -.45, .6))),
                tube(f"finger{h}1", f1, np.array([.44, .38, .30]) * r, "fur", 8, group=grp, up=palm),
                tube(f"thumb{h}", th, np.array([.46, .38, .28]) * r, "fur", 8, group=grp)]
    return [ball(f"palm{h}", c, np.c_[q, side, palm], (r * 1.02, r * .96, r * .66), "fur", group=grp),
            tube(f"finger{h}0", f0, np.array([.70, .62, .40]) * r, "fur", 8, 1.0, .72, group=grp, up=palm),
            tube(f"finger{h}1", f1, np.array([.42, .36, .28]) * r, "fur", 8, group=grp, up=palm),
            tube(f"thumb{h}", th, np.array([.46, .38, .28]) * r, "fur", 8, group=grp)]


def pressed(parts: list, act, i: int, R: float) -> list:
    """A face that is pushed against something gives way: what would go into the load is flattened and swells to the sides."""
    if act.x_press is None or act.x_press[i, 6] < .02:
        return parts
    at, n, w = act.x_press[i, :3], act.x_press[i, 3:6], float(act.x_press[i, 6])
    for p in parts:
        if isinstance(p, Part) and p.name != "skull":
            r = p.r.mean(axis=1)
            over = np.maximum(0, (p.path - at) @ n + r * .70) * w
            if over.max() > 0:
                p.path = p.path - n * np.minimum(over, R * .7)[:, None]
                p.r = p.r * (1 + .45 * np.minimum(1, over / (R * .5)))[:, None]
    return parts
