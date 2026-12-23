"""One set of body shapes per character and frame, used by both renderers: 2D draws their outlines, 3D builds meshes from them.

Everything is a tube along a path (a ball is a short tube), a mark painted on a tube, or a thin sheet such as a wing."""
from __future__ import annotations
import math, random, zlib
from dataclasses import dataclass, field
import numpy as np
from .skeleton import J, Dims, unit

UP = np.array([0, 0, 1.0])


@dataclass(eq=False)
class Part:
    name: str
    path: np.ndarray                # (n,3)
    r: np.ndarray                   # (n,2): half width sideways, half height
    colour: str                     # a role such as fur, belly, cloth; see colours()
    up: np.ndarray = field(default_factory=lambda: UP)          # (3,) or (n,3): which way the "height" radius points
    group: str = "body"             # body | far | near | head | behind | over
    line: float = 1.0               # outline strength in 2D
    on: str = ""                    # painted on that part: clipped to it in 2D


@dataclass(eq=False)
class Mark:
    """A stripe, spot or whisker lying on the skin."""
    path: np.ndarray
    normal: np.ndarray
    width: np.ndarray
    colour: str
    on: str
    group: str = "body"
    name: str = "mark"
    lies_on: object = None          # the tube below it, which can hide it when the body turns or bends back on itself


@dataclass(eq=False)
class Patch:
    """A coloured region of a skull, such as a hairline: a grid of points lying on the skin."""
    name: str
    pts: np.ndarray
    normal: np.ndarray
    colour: str
    on: str
    group: str = "head"


@dataclass(eq=False)
class Sheet:
    """Rows x columns of points: wings, capes, fins."""
    name: str
    pts: np.ndarray
    colour: str
    group: str = "near"
    ribs: int = 0
    closed: bool = False            # the last column meets the first: a skirt, not a wing


def cross(a, b) -> np.ndarray:
    """np.cross for 3-vectors, several times faster on the small arrays used here."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    return np.stack([a[..., 1] * b[..., 2] - a[..., 2] * b[..., 1], a[..., 2] * b[..., 0] - a[..., 0] * b[..., 2], a[..., 0] * b[..., 1] - a[..., 1] * b[..., 0]], axis=-1)


def grid(n: int) -> np.ndarray:
    """Positions along a tube, closer together at the ends so that they are round."""
    x = np.linspace(0, 1, n)
    return .35 * x + .65 * (1 - np.cos(math.pi * x)) / 2


def smooth_r(radii, n: int) -> np.ndarray:
    k = np.linspace(0, 1, len(radii))
    fine = np.interp(np.linspace(-.12, 1.12, 63), k, radii)
    w = np.hanning(9)
    fine = np.convolve(np.pad(fine, 4, "edge"), w / w.sum(), "valid")
    return np.interp(grid(n), np.linspace(-.12, 1.12, 63), fine)


def curve(p, n: int) -> np.ndarray:
    """Smooth resampling through the given points."""
    p = np.asarray(p, float)
    q = np.vstack([2 * p[0] - p[1], p, 2 * p[-1] - p[-2]])
    s = np.r_[0, np.cumsum(np.maximum(np.linalg.norm(np.diff(p, axis=0), axis=1), 1e-6))]
    x = np.interp(grid(n) * s[-1], s, np.arange(len(p)))
    i = np.minimum(x.astype(int), len(p) - 2)
    t = (x - i)[:, None]
    a, b, c, d = q[i], q[i + 1], q[i + 2], q[i + 3]
    return .5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t ** 3)


def frames(path, up):
    """Tangent, sideways and height axes along a path."""
    t = np.gradient(path, axis=0)
    t /= np.maximum(np.linalg.norm(t, axis=1, keepdims=True), 1e-9)
    u = np.broadcast_to(up, path.shape)
    a = cross(u, t)
    m = np.linalg.norm(a, axis=1, keepdims=True)
    weak = m[:, 0] < .12
    if weak.any():
        a[weak] = cross(np.broadcast_to(np.array([.94, .31, .13]), path.shape), t)[weak]
        m = np.linalg.norm(a, axis=1, keepdims=True)
    a = a / np.maximum(m, 1e-9)
    return t, a, cross(t, a)


def caps(n, a=1.0, b=1.0):
    """Rounded ends: a and b are how much of each end is closed (1 = fully round, 0 = open)."""
    u = grid(n)
    e = np.sqrt(np.clip(1 - (1 - np.clip(u / .14, 0, 1)) ** 2, 0, 1))
    f = np.sqrt(np.clip(1 - (1 - np.clip((1 - u) / .14, 0, 1)) ** 2, 0, 1))
    return np.maximum(.03, (1 - a + a * e) * (1 - b + b * f))


def tube(name, pts, radii, colour, n=14, wide=1.0, tall=1.0, ends=(1, 1), **kw) -> Part:
    path = curve(pts, n)
    r = smooth_r(radii, n) * caps(n, *ends)
    return Part(name, path, np.c_[r * wide, r * tall], colour, **kw)


def ball(name, c, B, size, colour, n=11, **kw) -> Part:
    """An ellipsoid. B: columns forward, left, up; size: half extents along them."""
    x = -np.cos(np.linspace(0, math.pi, n))
    r = np.sqrt(np.maximum(0, 1 - x * x))
    r[0] = r[-1] = .03
    return Part(name, c + np.outer(x * size[0], B[:, 0]), np.c_[r * size[1], r * size[2]], colour, up=B[:, 2], **kw)


def on_skin(p: Part, u, th, out=1.0):
    """Points and normals on a tube: u along it (0..1), th around it (0 = top, positive = to the left)."""
    n = len(p.path)
    t, a, b = frames(p.path, p.up)
    x = np.clip(np.asarray(u, float), 0, 1) * (n - 1)
    at = lambda v: np.stack([np.interp(x, np.arange(n), v[:, q]) for q in range(v.shape[1])], axis=1)
    P, A, B, R = at(p.path), at(a), at(b), at(p.r)
    s, c = np.sin(th)[:, None], np.cos(th)[:, None]
    normal = A * s * R[:, 1:] + B * c * R[:, :1]
    return P + (A * s * R[:, :1] + B * c * R[:, 1:]) * out, normal / np.maximum(1e-9, np.linalg.norm(normal, axis=1))[:, None]


def paint(p: Part, pattern: str, seed: int, colour="pattern", u0=.08, u1=.92) -> list[Mark]:
    """Coat patterns. The same seed gives the same coat in every film."""
    r, out = random.Random(seed), []
    size = float(p.r.mean())
    if pattern == "stripes":
        n = 8
        for i in range(n):
            for s in (1, -1):
                u = u0 + (u1 - u0) * (i + .5 + r.uniform(-.18, .18)) / n
                th = np.linspace(.10, r.uniform(1.35, 1.95), 7) * s
                q, m = on_skin(p, u + np.linspace(0, .035, 7) * r.choice((-1, 1)), th, 1.012)
                out.append(Mark(q, m, size * .27 * np.array([.55, 1, 1.1, 1, .75, .45, .08]), colour, p.name, p.group))
    elif pattern == "spots":
        for _ in range(22):
            u, th = r.uniform(u0, u1), r.uniform(-1.9, 1.9)
            q, m = on_skin(p, u + np.linspace(-.022, .022, 4), np.full(4, th) + np.linspace(-.12, .12, 4), 1.012)
            out.append(Mark(q, m, size * r.uniform(.13, .24) * np.array([.7, 1, 1, .7]), colour, p.name, p.group))
    elif pattern in ("bands", "scales"):
        n = 11 if pattern == "bands" else 9
        for i in range(n):
            th = np.linspace(-1.5, 1.5, 11)
            q, m = on_skin(p, np.full(11, u0 + (u1 - u0) * (i + .5) / n) + .02 * np.cos(th * 2), th, 1.012)
            out.append(Mark(q, m, size * (.80 if pattern == "bands" else .11) * np.sin(np.linspace(.12, math.pi - .12, 11)) ** .6, colour, p.name, p.group))
    for m in out:
        m.lies_on = p
    return out


BUILD = {"athletic": (.88, 1.0, .80, 1.14, .94), "slim": (.80, .92, .68, .95, .76), "barrel": (.94, 1.08, 1.14, 1.10, .88), "pear": (.95, 1.08, .98, .80, .58), "round": (.95, 1.16, 1.18, 1.0, .66)}
HOOF = ("pig", "horse", "deer", "cow", "elephant")
TAIL_R = {"long": (.85, .8, .7, .6, .5), "tuft": (.6, .5, .45, .42, .40), "brush": (.6, 1.5, 2.3, 2.4, 1.5, .25), "curl": (.62, .55, .5, .42, .3)}


def seed_of(ch) -> int:
    return zlib.crc32(f"{ch.name}{ch.appearance.species}".encode())


def body_parts(ch, act, i: int) -> list:
    d = Dims(ch)
    fwd = np.array([math.cos(act.yaw[i]), math.sin(act.yaw[i]), 0])
    left = np.array([-fwd[1], fwd[0], 0])
    g = d.girth / math.sqrt(float(act.squash[i]))
    out = {"quad": quad, "snake": snake}.get(d.family, dino if d.lean > .8 else bird if d.spec.wings else upright)(ch, d, act, i, fwd, left, g)
    a = ch.appearance
    if a.pattern != "none":
        trunk = next(p for p in out if p.name == "trunk")
        out += paint(trunk, a.pattern, seed_of(ch), u0=.12 if d.lean > .8 else .10, u1=.55 if d.lean > .8 else .92)
        if a.tail in ("long", "tuft") and a.pattern in ("stripes", "spots"):
            out += paint(next(p for p in out if p.name == "tail"), "bands", 1, u0=.25, u1=.98)
    if d.spec.wings:
        out += wings(ch, d, act, i, fwd, left)
    if a.clothing != "none":
        out += clothes(ch, d, act, i, fwd, left, g, out)
    return out


def leg(name, p, radii, d, n=12, colour="fur", group="near", up=None) -> Part:
    return tube(name, p, np.array(radii) * d.limb, colour, n, group=group, up=up if up is not None else UP, ends=(1, .3))


def paw(name, foot, d, fwd, left, pitch, group, colour="fur", size=(1.6, 1.2, .82)) -> Part:
    c, s = math.cos(pitch), math.sin(pitch)
    B = np.c_[fwd * c - UP * s, left, UP * c + fwd * s]
    return ball(name, foot + B[:, 0] * d.limb * .55 - UP * d.limb * .32, B, np.array(size) * d.limb, colour, group=group)


def tail_parts(ch, d, act, i, g, group="behind") -> list[Part]:
    a, p = ch.appearance, act.x_tail[i]
    if a.tail == "none" or a.tail == "heavy":
        return []
    if a.tail == "puff":
        return [ball("tail", p[-1], np.eye(3), (g * .40,) * 3, "belly", group=group)]
    out = [tube("tail", p, np.array(TAIL_R[a.tail]) * d.limb * (1.25 if a.tail == "brush" else 1.0), "pattern" if a.species == "horse" else "fur", 16, group=group, ends=(.5, 1))]
    if a.tail == "brush" and a.species != "horse":
        out.append(tube("tail_tip", p[-3:], np.array([1.0, 1.75, 1.25, .2]) * d.limb * 1.27, "belly", 8, group=group, ends=(.2, 1)))
    if a.tail == "tuft":
        out.append(tube("tail_tip", [p[-2], p[-1], 2 * p[-1] - p[-2]], np.array([.5, 1.5, 1.3, .15]) * d.limb, "pattern", 8, group=group))
    return out


def quad(ch, d, act, i, fwd, left, g):
    a, sp, out = ch.appearance, act.x_spine[i], []
    aim = unit(sp[-1] - sp[0])
    up = cross(aim, left)
    prof = np.array(BUILD[a.build]) * g
    ends = [sp[0] - aim * g * .75, *sp, sp[-1] + aim * g * .62]
    neck = act.x_neckline[i]
    if a.tail == "heavy":                                         # tail, back and neck are one line on reptiles
        tp = act.x_tail[i][::-1]
        out.append(tube("trunk", [*tp, *sp, sp[-1] + aim * g * .3], [g * .05, g * .26, g * .52, g * .80, *prof], "fur", 30, .95, .92, up=up))
    else:
        out.append(tube("trunk", ends, prof, "fur", 20, .86, 1.0, up=up))
    hd = act.joints[i, J["head"]]
    out.append(tube("neck", [sp[-1] - aim * g * .1, *neck, neck[-1] + (hd - neck[-1]) * .5], [g * .84, g * .74, max(g * .52, d.head * .66), d.head * .62, d.head * .60], "fur", 12, .88, 1.0, up=-fwd * .3 + UP, ends=(1, 0)))
    out.append(tube("belly", [q - up * g * .50 for q in ends[1:]], prof * .74, "belly", 16, .92, .84, up=up, on="trunk"))
    out.append(tube("throat", [sp[-1] + aim * g * .35 - up * g * .15, *(neck + fwd * d.head * .22 - UP * d.head * .10)], [g * .56, g * .5, d.head * .46], "belly", 10, up=UP, on="neck"))
    hoof = a.species in HOOF
    for f in range(4):
        front = f >= 2
        L = act.x_legs[i, f]
        top = min(2.0 if front else 2.5, .66 * g / d.limb)
        thick = (top, top * .78, 1.06, .95, 1.0) if front else (top, top * .95, 1.12, .92, 1.0)
        grp = f"leg{f}"
        name = f"leg{f}"
        root = L[0] + (up * g * .10)
        out.append(leg(name, [root, L[1], L[2], L[3]], thick, d, 14, group=grp, up=fwd))
        if a.species in ("fox", "wolf") or a.pattern == "bands":
            out.append(tube(f"sock{f}", [L[2] + (L[1] - L[2]) * .25, L[2], L[3]], np.array([.80, 1.0, 1.04]) * d.limb, "pattern", 8, group=grp, up=fwd, ends=(.4, .3), on=name))
        k = f if f < 2 else 2 + (f - 2)
        pitch = float(act.foot_pitch[i, k]) if act.foot_pitch.shape[1] > k else 0.0
        socks = a.species == "fox"
        out.append(paw(f"paw{f}", L[3], d, fwd, left, -pitch * .8, grp, "hoof" if hoof else "pattern" if socks else "fur", (1.15, 1.10, .92) if hoof else (1.6, 1.25, .85)))
    if a.tail != "heavy":
        out += tail_parts(ch, d, act, i, g)
    if a.hair == "crest":
        out += crest(d, [*neck[::-1], sp[-1] + up * g * .6, *(sp[::-1][1:] + up * g * .75 if a.species != "horse" else [])], fwd, act.drag[i], a.species == "horse")
    if a.species == "crocodile":
        out += crest(d, [q + up * g * .72 for q in sp[::-1]], fwd, np.zeros(3), False, .55)
    return out


def crest(d, line, fwd, drag, flowing, k=1.0) -> list[Part]:
    """Spines along the back, or a horse's mane."""
    p, out = curve(line, 12), []
    t, a, b = frames(p, UP)
    for q in range(1, 12):
        n = b[q] if b[q][2] > -.2 else -b[q]
        base = p[q] + n * d.head * .35 * k
        if flowing and q < 8:
            tip = base + n * d.head * .25 - UP * d.head * .85 + a[q] * d.head * .55 + drag * .8
            out.append(tube(f"mane{q}", [base, base + n * d.head * .35 + a[q] * d.head * .28 + drag * .3, tip], np.array([.24, .30, .05]) * d.head, "pattern", 8, group="over"))
        elif not flowing:
            h = d.head * (.62 - .035 * q) * k
            out.append(tube(f"spine{q}", [base - n * h * .4, base + n * h * .3 + t[q] * h * .15, base + n * h * .9 + t[q] * h * .55], np.array([.40, .26, .03]) * h, "accent", 6, .42, 1.0, up=t[q], group="over"))
    return out


def snake(ch, d, act, i, fwd, left, g):
    p = act.x_spine[i]
    t = np.gradient(p, axis=0)
    t /= np.maximum(1e-9, np.linalg.norm(t, axis=1, keepdims=True))
    back = UP - t * t[:, 2:] - fwd * .5 * np.abs(t[:, 2:])
    back = back / np.maximum(1e-6, np.linalg.norm(back, axis=1))[:, None]
    n = 46
    path, B = curve(p[::-1], n), curve(back[::-1], n)
    u = grid(n)
    prof = np.interp(u, [0, .08, .3, .6, .82, .93, 1], [.10, .34, .80, 1.05, 1.0, .82, .78]) * g
    trunk = Part("trunk", path, np.c_[prof * 1.05, prof], "fur", up=B)
    belly = Part("belly", path - B * prof[:, None] * .58, np.c_[prof * .86, prof * .70], "belly", up=B, on="trunk")
    return [trunk, belly]


def dino(ch, d, act, i, fwd, left, g):
    j, a = act.joints[i], ch.appearance
    hips, chest, neck, nl = j[J["hips"]], j[J["chest"]], j[J["neck"]], act.x_neckline[i]
    axis = unit(neck - hips)
    up = cross(axis, left)
    tp = act.x_tail[i][::-1]
    path = [*tp, hips, (hips + chest) / 2, chest, *nl[1:], nl[-1] + (j[J["head"]] - nl[-1]) * .4]
    rad = [g * .04, *(g * np.linspace(.10, .72, len(tp) - 1)), g * 1.02, g * 1.0, g * .90, *np.linspace(g * .66, d.head * .60, len(nl) - 1), d.head * .58]
    # radii belong to the points; resampling is by length, so carry them along with it
    pp = np.asarray(path)
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(pp, axis=0), axis=1))]
    n = 38
    r = np.interp(grid(n) * s[-1], s, rad) * caps(n, 1, 0)
    trunk = Part("trunk", curve(path, n), np.c_[r * .88, r], "fur", up=up * .6 + UP * .4)
    low = [q - up * g * .42 for q in (hips - axis * g * .9, hips, (hips + chest) / 2, chest)] + [q + fwd * d.head * .14 - UP * d.head * .14 for q in nl[1:]]
    out = [trunk, tube("belly", low, [g * .45, g * .76, g * .76, g * .68, g * .52, d.head * .52, d.head * .46, d.head * .44], "belly", 20, .84, .9, up=up, on="trunk")]
    for h, s in enumerate("lr"):
        L, sg = act.x_legs[i, h], 1 if h == 0 else -1
        top = min(3.0, .80 * g / d.limb)
        out.append(leg(f"leg{h}", [L[0], L[1], L[2], L[3]], (top, top * .82, 1.15, .95, 1.05), d, 14, group=f"leg{h}", up=fwd))
        lift = -float(act.foot_pitch[i, h])
        for q, side in enumerate((-.55, 0, .55)):
            dirn = unit(fwd * math.cos(side) + left * math.sin(side) + UP * lift * .5)
            tip = L[3] + dirn * d.limb * 2.3 - UP * d.limb * .55
            out.append(tube(f"toe{h}{q}", [L[3] - UP * d.limb * .2, L[3] + dirn * d.limb * 1.2 - UP * d.limb * .45, tip], np.array([.85, .62, .42]) * d.limb, "fur", 7, group=f"leg{h}"))
            out.append(tube(f"claw{h}{q}", [tip - dirn * d.limb * .1, tip + dirn * d.limb * .62 - UP * d.limb * .10], np.array([.36, .04]) * d.limb, "horn", 5, group=f"leg{h}"))
        sho, elb, hand = (j[J[f"{s}_{q}"]] for q in ("sho", "elb", "hand"))
        out.append(tube(f"arm{h}", [sho, elb, hand], np.array([1.0, .72, .55]) * d.limb, "fur", 10, group=f"arm{h}"))
        q = unit(hand - elb)
        for k in (-1, 1):
            out.append(tube(f"finger{h}{k}", [hand, hand + unit(q + left * k * .45 * sg - UP * .35) * d.limb * .95], np.array([.40, .05]) * d.limb, "horn", 5, group=f"arm{h}"))
    if a.hair == "crest":
        out += crest(d, [*nl[::-1], chest + up * g * .7, hips + up * g * .8, *(tp[::-1][1:6] + UP * g * .4)], fwd, np.zeros(3), False)
    return out


def bird(ch, d, act, i, fwd, left, g):
    j = act.joints[i]
    hips, chest, neck, nl = j[J["hips"]], j[J["chest"]], j[J["neck"]], act.x_neckline[i]
    axis = unit(neck - hips)
    up = cross(axis, left)
    path = [hips - axis * g * 1.0, hips, (hips + chest) / 2, chest, neck, nl[-1] + (j[J["head"]] - nl[-1]) * .5]
    out = [tube("trunk", path, [g * .55, g * 1.0, g * 1.06, g * .95, d.head * .80, d.head * .78], "fur", 20, .92, 1.0, up=up, ends=(1, 0)),
           tube("belly", [q - up * g * .20 + fwd * g * .10 for q in path[1:5]], [g * .7, g * .95, g * .9, d.head * .62], "belly", 14, .86, .95, up=up, on="trunk")]
    t = act.x_tail[i]
    for k in range(-1, 2):
        tip = t[0] + (t[-1] - t[0]) * (1.0 if ch.appearance.tail == "brush" else 1.6) + left * k * g * .42
        out.append(tube(f"plume{k + 1}", [t[0] + axis * g * .3, (t[0] + tip) / 2 + left * k * g * .1, tip], np.array([.22, .26, .20]) * g, "pattern" if k else "fur", 8, 1.0, .30, group="behind"))
    for h in range(2):
        L = act.x_legs[i, h]
        out.append(leg(f"leg{h}", [L[0], L[1], L[2], L[3]], (2.4, 1.7, .72, .62, .62), d, 12, "leg", group=f"leg{h}", up=fwd))
        for q in range(4):
            side = (-.6, 0, .6, math.pi)[q]
            tip = L[3] + (fwd * math.cos(side) + left * math.sin(side)) * d.limb * (2.7 if q < 3 else 1.5) - UP * d.limb * .75
            out.append(tube(f"toe{h}{q}", [L[3] - UP * d.limb * .3, (L[3] + tip) / 2 - UP * d.limb * .1, tip], np.array([.62, .5, .30]) * d.limb, "leg", 6, group=f"leg{h}"))
    return out


def upright(ch, d, act, i, fwd, left, g):
    """People and animals that walk on two legs."""
    j, a = act.joints[i], ch.appearance
    hips, chest, neck, hd = (j[J[q]] for q in ("hips", "chest", "neck", "head"))
    axis = unit(neck - hips)
    f = unit(cross(left, axis))
    human = a.rig == "human"
    prof = np.array(BUILD[a.build] if not human else (.84, .92, .80, 1.04, .80)) * g
    out = [tube("trunk", [hips - axis * g * .50, hips, (hips + chest) / 2, chest, neck + axis * g * .05], prof, "cloth2" if human else "fur", 20, 1.0, .80 if human else .92, up=-f),
           tube("neck", [chest, neck, neck + (hd - neck) * .6], [g * .40, max(.34 * d.head, g * .32), .36 * d.head] if human else [g * .5, d.head * .5, d.head * .5], "fur", 8, up=-f)]
    if not human:
        out.append(tube("belly", [q + f * g * .20 for q in (hips - axis * g * .3, hips, (hips + chest) / 2, chest)], prof[:4] * .80, "belly", 14, .86, .92, up=-f, on="trunk"))
    for h, s in enumerate("lr"):
        sg = 1 if h == 0 else -1
        L = act.x_legs[i, h]
        up_leg = (1.9, 1.5, 1.15, 1.0) if human else (1.8, 1.45, 1.1, 1.0)
        out.append(leg(f"leg{h}", [L[0], L[1], L[2], L[3]], up_leg, d, 12, "cloth2" if human else "fur", group=f"leg{h}", up=fwd))
        out.append(paw(f"paw{h}", L[3], d, unit(fwd + left * sg * .16), left, -float(act.foot_pitch[i, h]), f"leg{h}", "shoe" if human else "dark", (2.1, 1.25, .95)))
        sho, elb, hand = (j[J[f"{s}_{q}"]] for q in ("sho", "elb", "hand"))
        out.append(tube(f"arm{h}", [sho, elb, hand], np.array([1.25, 1.0, .82]) * d.limb, "fur", 12, group=f"arm{h}", ends=(1, .3)))
        out += hand_parts(d, elb, hand, fwd, left, sg, h)
    out += tail_parts(ch, d, act, i, g)
    return out


def hand_parts(d, elb, hand, fwd, left, sg, h) -> list[Part]:
    """A cartoon hand: palm, three fingers and a thumb, slightly curled."""
    q = unit(hand - elb)
    side = unit(cross(q, UP), tuple(fwd))                      # across the fingers
    palm = cross(side, q)
    r, out = d.limb, []
    out.append(ball(f"palm{h}", hand + q * r * .45, np.c_[q, side, palm], (r * 1.15, r * 1.02, r * .66), "fur", group=f"arm{h}"))
    for k in (-1, 0, 1):
        a0 = hand + q * r * 1.1 + side * k * r * .62
        out.append(tube(f"finger{h}{k}", [a0, a0 + q * r * .75 + side * k * r * .10, a0 + q * r * 1.30 + side * k * r * .14 - palm * r * .28], np.array([.42, .40, .34]) * r, "fur", 7, group=f"arm{h}"))
    t0 = hand + q * r * .30
    v = unit(UP * .8 + q * .5 + fwd * .3)
    out.append(tube(f"thumb{h}", [t0, t0 + v * r * .9, t0 + v * r * 1.25 + q * r * .35], np.array([.48, .42, .34]) * r, "fur", 7, group=f"arm{h}"))
    return out


def wings(ch, d, act, i, fwd, left) -> list:
    out, dragon = [], ch.appearance.rig == "dragon"
    for h, s in enumerate((1, -1)):
        w = act.x_wings[i, h]
        lead = curve(w, 9)
        span = np.linalg.norm(w[-1] - w[0])
        opened = np.clip(abs(float((w[-1] - w[0]) @ left)) / max(1e-6, span) * 1.4 - .3, 0, 1)
        chord = unit(-fwd * (.95 * opened + .35) - UP * (1.0 - .70 * opened)) * d.H * (.18 + .18 * opened)
        if not dragon:
            chord = unit(-fwd * (.9 * opened + .75) - UP * (.55 - .25 * opened)) * d.H * (.20 + .10 * opened)
        rows = []
        for u in np.linspace(0, 1, 6):
            edge = 1 - (.17 * np.abs(np.sin(np.linspace(0, math.pi * (3 if dragon else 4), 9))) if not dragon else .22 * np.abs(np.sin(np.linspace(0, math.pi * 3, 9)))) * (u > .9)
            taper = np.linspace(1.0, .42, 9) * edge
            bulge = cross(unit(w[-1] - w[0]), unit(chord)) * math.sin(math.pi * u) * d.H * .03 * s
            rows.append(lead + np.outer(taper * u, chord) + bulge)
        out.append(Sheet(f"wing{h}", np.array(rows), "accent" if dragon else "pattern", group=f"wing{h}", ribs=3 if dragon else 4))
        out.append(tube(f"wingbone{h}", lead, np.array([1.1, .8, .6, .35]) * d.limb, "fur", 12, group=f"wing{h}"))
    return out


def clothes(ch, d, act, i, fwd, left, g, parts) -> list:
    a, j, out = ch.appearance, act.joints[i], []
    trunk = next(p for p in parts if p.name == "trunk")
    neckp = next((p for p in parts if p.name == "neck"), None)
    drag = act.drag[i]
    if a.clothing in ("shirt", "vest", "dress"):
        t, s, b = frames(trunk.path, trunk.up)
        n = len(trunk.path)
        lo, hi = (int(n * .30), n - 1) if a.clothing != "dress" else (int(n * .42), n - 1)
        out.append(Part("shirt", trunk.path[lo:hi], trunk.r[lo:hi] * 1.05 + d.limb * .10, "cloth", up=trunk.up, group="body"))
        if a.clothing in ("shirt", "dress") and d.hands == "hands":
            for h, q in enumerate("lr"):
                sho, elb = j[J[f"{q}_sho"]], j[J[f"{q}_elb"]]
                out.append(tube(f"sleeve{h}", [sho, sho + (elb - sho) * .85], np.array([1.62, 1.45]) * d.limb, "cloth", 8, group=f"arm{h}", ends=(1, .15)))
        if a.clothing == "dress" and getattr(act, "x_cloth", None) is not None:
            hips = j[J["hips"]]
            axis = unit(j[J["neck"]] - hips)
            rings = act.x_cloth[i]
            belt = rings[0] - rings[0].mean(axis=0)
            belt = belt - np.outer(belt @ axis, axis)
            belt /= np.maximum(1e-6, np.linalg.norm(belt, axis=1))[:, None]
            deep = belt @ fwd
            waist = hips + axis * g * .62 + (belt - np.outer(deep, fwd) * .24) * (g * .98 + d.limb * .15)
            rows = curve(np.stack([waist, *rings]).reshape(4, -1), 8).reshape(8, -1, 3)
            out.append(Sheet("skirt", np.concatenate([rows, rows[:, :1]], axis=1), "cloth", group="skirt", closed=True))
        elif a.clothing == "dress":                                # films baked before the cloth had its own movement
            hips, knee = j[J["hips"]], (j[J["l_knee"]] + j[J["r_knee"]]) / 2
            low = hips + (knee - hips) * 1.15 + drag * .30
            spread = max(g * 1.35, .62 * abs(float((j[J["l_knee"]] - j[J["r_knee"]]) @ fwd)) + g * .9)
            out.append(tube("skirt", [hips + (hips - knee) * .55, hips, low], [g * .98, g * 1.10, spread], "cloth", 12, 1.0, .92, up=-fwd, ends=(0, 0), group="skirt"))
    if a.clothing == "scarf":
        if d.family == "snake":
            k = int(len(trunk.path) * .88)
            c, ax, r = trunk.path[k], unit(trunk.path[k + 1] - trunk.path[k]), float(trunk.r[k, 0]) * 1.05
        elif neckp is not None:
            k = int(len(neckp.path) * (.45 if d.family == "quad" else .60))
            c, ax, r = neckp.path[k], unit(neckp.path[k + 1] - neckp.path[k]), float(neckp.r[k].max()) * 1.02
        else:
            k = int(len(trunk.path) * .86)
            c, ax, r = trunk.path[k], unit(trunk.path[k + 1] - trunk.path[k]), float(trunk.r[k].max()) * .98
        out.append(tube("scarf", [c - ax * r * .34, c, c + ax * r * .30], [r * 1.10, r * 1.16, r * 1.06], "cloth", 9, up=trunk.up if np.ndim(trunk.up) == 1 else UP, ends=(.55, .55), group="over"))
        a0 = c + fwd * r * .75 + left * r * .35 - UP * r * .35
        for q in (0, 1):
            tip = a0 - UP * r * (1.35 - .35 * q) + left * r * (.25 - .5 * q) + fwd * r * .25 + drag * 1.1
            out.append(tube(f"scarf_end{q}", [a0, (a0 + tip) / 2 + fwd * r * .2 + drag * .3, tip], np.array([.24, .30, .32]) * r, "cloth", 8, 1.0, .35, up=fwd, group="over", ends=(1, .4)))
    if a.clothing == "cape":
        n0 = j[J["neck"]]
        top = [n0 + left * g * k for k in np.linspace(-.8, .8, 7)]
        rows = [np.array(top) - fwd * g * (.30 + .55 * u) - UP * u * (n0[2] * .72) + drag * u * 1.6 + np.outer(np.linspace(-1, 1, 7), left) * g * .45 * u for u in np.linspace(0, 1, 7)]
        out.append(Sheet("cape", np.array(rows), "cloth", group="behind"))
    return out
