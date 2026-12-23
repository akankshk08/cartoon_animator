"""Inked 2D drawing of the shared body shapes: merged outlines, cel shading, coat patterns, and animal or human faces."""
from __future__ import annotations
import math
import numpy as np
import skia
from . import anatomy as A
from .anatomy_head import hairline, colours, head_parts
from .draw2d import Ink, blob, fill, ink, mix, rgb
from .face import FI
from .skeleton import J, Dims

DIRS = np.stack([np.cos(np.linspace(0, 2 * math.pi, 40, endpoint=False)), np.sin(np.linspace(0, 2 * math.pi, 40, endpoint=False))], axis=1)
RINGS = np.linspace(0, 2 * math.pi, 20, endpoint=False)


class Lens:
    """World to page for one frame."""

    def __init__(self, cam, ci, H):
        self.cam, self.ci, self.H = cam, ci, H
        self.off = np.array([cam.aspect * H / 2, H / 2])
        self.toward = -cam.basis(ci)[2]

    def __call__(self, p):
        q, z = self.cam.project(np.asarray(p).reshape(-1, 3), self.ci)
        return q * self.H + self.off, z


def poly(path, pts):
    path.addPoly([skia.Point(float(x), float(y)) for x, y in pts], True)


def fuse(path) -> skia.Path:
    """One outline without inner edges. Skia gives up on a few tangled shapes; those are drawn as they are."""
    try:
        return skia.Simplify(path) or path
    except RuntimeError:
        return path


def silhouette(part, lens) -> skia.Path:
    """The page outline of a tube: hulls of neighbouring cross-sections, all wound the same way so they fuse when filled."""
    out = skia.Path()
    out.setFillType(skia.PathFillType.kWinding)
    if isinstance(part, A.Sheet):
        q, _ = lens(part.pts)
        g = q.reshape(*part.pts.shape[:2], 2)
        if part.closed:
            return hulls(np.concatenate([g[:-1], g[1:]], axis=1), out)
        edge = np.vstack([g[0], g[1:, -1], g[-1, ::-1][1:], g[1:-1, 0][::-1]])
        poly(out, edge)
        return out
    t, a, b = A.frames(part.path, part.up)
    c, s = np.cos(RINGS)[None, :, None], np.sin(RINGS)[None, :, None]
    ring = part.path[:, None] + a[:, None] * c * part.r[:, None, :1] + b[:, None] * s * part.r[:, None, 1:]
    q, _ = lens(ring)
    q = q.reshape(len(part.path), len(RINGS), 2)
    return hulls(np.concatenate([q[:-1], q[1:]], axis=1), out)


def hulls(pair, out) -> skia.Path:
    """Adds the convex outline of each row of points: (rows, points, 2)."""
    far = np.argmax(np.einsum("kpi,di->kdp", pair, DIRS), axis=2)
    hull = np.take_along_axis(pair, far[:, :, None], axis=1)
    for h in hull:
        poly(out, h)
    return out


class Brush:
    """Draws groups of shapes: ink first, colour on top, so that only the outer edge of a group keeps a line."""

    def __init__(self, cv, ik: Ink, w, scale, pal):
        self.cv, self.ik, self.w, self.k, self.pal = cv, ik, w, scale, pal

    def c(self, role, far=0.0):
        c = self.ik.c(self.pal.get(role, role))
        return mix(c, self.ik.shade, .22 * far) if far else c

    def group(self, items, far=0.0, crease=0.0):
        """items: (part, path). Same-group shapes fuse; painted parts are clipped to the shape they lie on."""
        ik, cv = self.ik, self.cv
        solid = [(p, q) for p, q in items if not getattr(p, "on", "")]
        paint = [(p, q) for p, q in items if getattr(p, "on", "")]
        for p, q in solid:
            ln = getattr(p, "line", 1.0)
            if ln > 0:
                cv.drawPath(q, ink(ik.line(self.pal.get(p.colour, p.colour)), 2 * self.w * ln, 1))
        for p, q in solid:
            self.shade(q, self.c(p.colour, far), float(np.max(p.r)) if hasattr(p, "r") else .1)
            for o, oq in paint:
                if o.on == p.name and not isinstance(o, A.Mark):
                    cv.save()
                    cv.clipPath(q, skia.ClipOp.kIntersect, True)
                    self.shade(oq, self.c(o.colour, far), float(o.r.max()) if hasattr(o, "r") else float(p.r.max()))
                    cv.restore()
            for o, oq in paint:
                if o.on == p.name and isinstance(o, A.Mark) and oq is not None:
                    cv.save()
                    cv.clipPath(q, skia.ClipOp.kIntersect, True)
                    cv.drawPath(oq, fill(self.c(o.colour, far)))
                    cv.restore()
        if crease:
            for p, q in solid:
                if p.name.startswith("leg"):
                    cv.save()
                    cv.clipPath(q, skia.ClipOp.kIntersect, True)
                    cv.drawPath(fuse(q), ink(ik.line(self.pal.get(p.colour, p.colour)), self.w * 1.6, crease))
                    cv.restore()

    def shade(self, q, c, r):
        """Two hard tones: the shape again, moved toward the light, over its shadow colour."""
        cv, s = self.cv, r * self.k
        dark = mix(tuple(a * b for a, b in zip(c, (.80, .74, .84))), self.ik.shade, .19)
        if self.ik.anime:                                                      # cooler, clearer shadow
            dark = mix(tuple(a * b for a, b in zip(c, (.70, .66, .84))), "#5A4FA0", .14)
        cv.drawPath(q, fill(dark))
        cv.save()
        cv.clipPath(q, skia.ClipOp.kIntersect, True)
        m = skia.Path(q)
        m.offset(self.ik.dir[0] * s * (.50 if self.ik.anime else .42), self.ik.dir[1] * s * (.36 if self.ik.anime else .30))
        cv.drawPath(m, fill(c))
        # the light edge must reach the outline on the lit side
        cv.restore()


def patch_path(p, lens) -> skia.Path:
    """The part of a skin region that faces the camera."""
    q, _ = lens(p.pts)
    q = q.reshape(*p.pts.shape[:2], 2)
    see = p.normal @ lens.toward > -.02
    out = skia.Path()
    out.setFillType(skia.PathFillType.kWinding)
    for r in range(q.shape[0] - 1):
        for c in range(q.shape[1] - 1):
            if see[r:r + 2, c:c + 2].any():
                quad = np.array([q[r, c], q[r, c + 1], q[r + 1, c + 1], q[r + 1, c]])
                m = quad.mean(axis=0)
                poly(out, m + (quad - m) * 1.06)
    return fuse(out)


def covered(m, lens) -> np.ndarray:
    """Which points of a stripe lie behind a nearer stretch of the same body: a tail behind a chest, the far side of a coil."""
    p = m.lies_on
    if p is None:
        return np.zeros(len(m.path), bool)
    v = p.path[None] - m.path[:, None]
    ahead = v @ lens.toward
    aside = np.linalg.norm(v - ahead[..., None] * lens.toward, axis=2)
    run = np.gradient(p.path, axis=0)[np.linalg.norm(v, axis=2).argmin(axis=1)]
    end_on = np.abs(run @ lens.toward) > .7 * np.linalg.norm(run, axis=1)                 # looking along the body, its sides are only a sliver
    return ((ahead > p.r.max(axis=1)) & (aside < .9 * p.r.min(axis=1))).any(axis=1) | (end_on & (m.normal @ lens.toward < .2))


def mark_path(m, lens) -> skia.Path | None:
    """Only the part of a stripe that faces the camera and is not behind another part of the body."""
    see = (m.normal @ lens.toward > -.05) & ~covered(m, lens)
    if see.sum() < 2:
        return None
    k = np.flatnonzero(see)
    q, z = lens(m.path[k[0]:k[-1] + 1])
    w = m.width[k[0]:k[-1] + 1] * lens.H * (.5 / math.tan(math.radians(lens.cam.fov[lens.ci]) / 2)) / np.maximum(z, .2) * .5
    t = np.gradient(q, axis=0)
    n = np.c_[-t[:, 1], t[:, 0]] / np.maximum(1e-6, np.linalg.norm(t, axis=1))[:, None]
    return blob([*(q + n * w[:, None]), *(q - n * w[:, None])[::-1]])


def draw_creature(cv, ch, act, i, cam, ci, ik: Ink, H, cam_yaw):
    """Same contract as draw2d.draw_character: returns a function that draws what belongs in front of a held object."""
    d, lens, pal = Dims(ch), Lens(cam, ci, H), colours(ch)
    parts = A.body_parts(ch, act, i)
    head, hp = head_parts(ch, act, i)
    _, z0 = lens(act.joints[i, J["chest"]])
    k = .5 / math.tan(math.radians(cam.fov[ci]) / 2) / max(.2, float(z0[0])) * H
    w = max(1.0, min(H * .0052, k * d.H * .0080)) * (.70 if ik.anime else 1)
    br = Brush(cv, ik, w, k, pal)
    shape = lambda p: (p, mark_path(p, lens) if isinstance(p, A.Mark) else patch_path(p, lens) if isinstance(p, A.Patch) else silhouette(p, lens))
    groups: dict[str, list] = {}
    for p in parts:
        groups.setdefault(p.group, []).append(shape(p))

    def depth(items):
        p = next(q for q, _ in items if not isinstance(q, (A.Mark, A.Patch)))
        c = p.pts.reshape(-1, 3).mean(axis=0) if isinstance(p, A.Sheet) else p.path.mean(axis=0)
        return float((c - act.joints[i, J["chest"]]) @ lens.toward)            # positive = closer to the camera than the chest

    def nearness(g, v):
        """Quadruped legs: the camera's side of the body first; seen end-on, the front or the hind pair."""
        if d.family != "quad" or not g.startswith("leg"):
            return depth(v)
        k = int(g[3:])
        side = (1 if k % 2 == 0 else -1) * float(np.array([-math.sin(act.yaw[i]), math.cos(act.yaw[i]), 0]) @ lens.toward)
        end = (1 if k >= 2 else -1) * face_on
        return (side if abs(side) > .30 else end) * d.H
    face_on = float(np.array([math.cos(act.yaw[i]), math.sin(act.yaw[i]), 0]) @ lens.toward)
    limbs = sorted(((nearness(g, v), g) for g, v in groups.items() if g not in ("body", "over", "behind", "skirt")))
    edge = -.02 * d.H if d.family == "quad" else 0.0
    tail_first = face_on > -.25
    if tail_first and "behind" in groups:
        br.group(groups["behind"])
    late = []
    for z, g in limbs:
        if z < edge:
            br.group(groups[g], far=1.0 if abs(face_on) < .75 else .4)
        else:
            late.append(g)
    arms = [g for g in late if g.startswith(("arm", "wing"))]
    legs = [g for g in late if g not in arms]
    head_behind = float((head.c - act.joints[i, J["neck"]]) @ lens.toward) < -.25 * d.head and face_on < -.5
    if head_behind:
        draw_head(br, ch, act, i, head, hp, lens, shape, k)
    trunk = groups.get("body", [])
    br.group([*trunk, *[q for g in legs for q in groups[g]]], crease=.38)
    if "skirt" in groups:                                      # cloth hangs over the legs
        br.group([*[q for q in trunk if q[0].name == "shirt"], *groups["skirt"]])
    if not tail_first and "behind" in groups:
        br.group(groups["behind"])
    if "over" in groups:
        br.group(groups["over"])
    if not head_behind:
        draw_head(br, ch, act, i, head, hp, lens, shape, k)
    return lambda: [br.group(groups[g]) for g in arms] and None


def draw_head(br: Brush, ch, act, i, h, parts, lens, shape, k):
    cv, ik, w, a = br.cv, br.ik, br.w, ch.appearance
    toward = lens.toward @ h.B                                                  # camera direction in head axes
    facing = float(toward[0])
    named: dict[str, list] = {}
    for p in parts:
        named.setdefault(p.group, []).append(shape(p))
    if "mane" in named and facing > -.35:
        br.group(named["mane"])
    # the ear on the far side goes behind the skull
    earz = {}
    for p, q in named.get("ear", []):
        s = 1 if p.name.endswith("1") and not p.name.endswith("-1") else -1
        earz.setdefault(s, []).append((p, q))
    far_ears = [s for s in earz if s * toward[1] < -.12 or (facing > .55 and a.ears not in ("flop",))]
    for s in far_ears:
        br.group(earz[s])
    group = named["head"]
    whisk = [(p, q) for p, q in group if p.name.startswith("whisker")] if group else []
    marks = [(p, q) for p, q in group if isinstance(p, (A.Mark, A.Patch))]
    solid = [(p, q) for p, q in group if not isinstance(p, (A.Mark, A.Patch)) and not p.name.startswith("whisker")]

    def z(p):
        return float((p.path.mean(axis=0) - h.c) @ lens.toward)
    back = [x for x in solid if x[0].name != "skull" and z(x[0]) < -.07 * h.R]
    front = [x for x in solid if x not in back and x[0].name != "skull"]
    for x in back:
        br.group([x])
    skull = next(x for x in solid if x[0].name == "skull")
    bumps = [x for x in front if x[0].name.startswith("bump")]
    front = [x for x in front if x not in bumps]
    br.group([skull, *marks, *bumps])
    if facing > -.45:
        eyes(br, h, lens, k, under=a.snout in ("jaw", "serpent"))
    # muzzles come forward one after another; painted cheeks go with the snout
    done = set()
    for x in front:
        if x[0].on or x[0].name in done:
            continue
        kin = [y for y in front if y[0].on == x[0].name]
        br.group([x, *kin])
    if h.muz and facing > -.3:
        mouth(br, h, lens)
        for x in front:
            if x[0].name == "nose" and a.snout != "pig":
                br.group([x])
    for p, q in whisk:
        pts, _ = lens(p.path)
        cv.drawPath(blob(pts, False), ink(br.c("whisker"), max(1, w * .7), .8))
    nose = next((p for p, _ in front if p.name in ("nose", "disc")), None)
    if nose is not None and facing > -.2 and a.snout not in ("jaw", "serpent", "beak"):
        c, _ = lens(nose.path.mean(axis=0) + h.B[:, 2] * h.R * .045 + lens.toward * h.R * .1)
        r = float(nose.r.max()) * k
        cv.drawOval(skia.Rect.MakeXYWH(c[0, 0] - r * .55, c[0, 1] - r * .30, r * .55, r * .30), fill("#FFFFFF", .6))
    for s in earz:
        if s not in far_ears:
            br.group(earz[s])
    if "mane" in named and facing <= -.35:
        br.group(named["mane"])
    if "over" in named:
        br.group([x for x in named["over"] if facing > -.5 or z(x[0]) > 0])
    if a.hair in ("short", "long", "bun") and ik.anime:
        shine(br, h, lens)
    if a.glasses and facing > -.1:
        glasses(br, h, lens, k)


def shine(br, h, lens):
    """The band of light on drawn hair, broken into strokes."""
    s = hairline(h)
    f = np.arange(-6, 7) % 32                                              # around the front of the crown
    lo, hi = s.pts[6, f], s.pts[7, f]
    see = s.normal[6, f] @ lens.toward > .1
    if see.sum() < 4:
        return
    lift = h.B[:, 2] * h.R * .16 + lens.toward * h.R * .1
    a, _ = lens(lo[see] + lift)
    b, _ = lens(np.where(np.arange(len(f))[:, None] % 2 == 0, hi, lo + (hi - lo) * .45)[see] + lift)
    br.cv.drawPath(blob([*a, *b[::-1]]), fill(mix(br.c("pattern"), "#FFFFFF", .55), .55))


def eyes(br, h, lens, k, under=False, only=0):
    """only: draw just that eye (1 = the character's left, -1 = the right)."""
    cv, ik, w, a = br.cv, br.ik, br.w, h.a
    get, R = h.get, h.R * k
    lid, tilt = get("lid"), get("brow_tilt")
    skin = br.pal["fur"]
    roll = float(h.act.head[h.i, 2])
    right = lens.cam.basis(lens.ci)[0]
    lr = 1 if float(h.B[:, 1] @ right) >= 0 else -1                              # which way the character's left lies on the page
    for s in (only,) if only else (1, -1):
        p, n, size = h.eye(s)
        see = float((h.B @ n) @ lens.toward)
        if see < (.34 if a.snout == "serpent" else .10):
            continue
        (x, y), _ = (v[0] for v in lens(p))
        fx = max(.34, min(1, see * 1.15)) ** .8
        rx, ry = R * .245 * fx * size, R * .32 * size * (1 + .12 * max(0, lid - 1))
        rot = -roll * lr
        inner = -1 if x > lens(h.on(0, 0))[0][0, 0] else 1                      # page direction of the nose
        if ik.anime:
            from .anime2d import eye as anime_eye
            anime_eye(cv, ik, x, y, rx, ry, gaze=(float(h.B[:, 0] @ right) * .45 - get("gaze_x") * lr, get("gaze_y")), iris=br.pal["iris"], lid=lid, tilt=tilt, smile=get("smile"), pupil=get("pupil"), w=w, skin=skin, inner=inner,
                      slit=a.snout in ("serpent", "jaw") or a.species in ("cat", "fox"), lash=br.pal["pattern"] if a.rig == "human" else "#1A1026", soft=a.snout in ("serpent", "jaw", "beak"), human=a.rig == "human")
            brow(br, h, lens, a, n, size, s, tilt, get, skin, w, R)
            continue
        from .draw2d import ellipse_pts
        if lid < .14:                                                          # shut: one curved line, not a ring
            up = -1 if get("smile") > .45 else 1
            c, z = math.cos(rot), math.sin(rot)
            u = np.linspace(-1, 1, 9)
            px, py = u * rx * 1.05, up * ry * .34 * (1 - u * u) + ry * (.30 if up < 0 else .10)
            cv.drawPath(blob(np.c_[x + px * c - py * z, y + px * z + py * c], False), ink(ik.line(skin), w * 1.9))
            brow(br, h, lens, a, n, size, s, tilt, get, skin, w, R)
            continue
        eye = blob(ellipse_pts(x, y, rx, ry, rot))
        slit = a.snout in ("serpent", "jaw") or a.species in ("cat", "fox")
        cv.drawPath(eye, fill("#FFFFFF" if a.snout != "serpent" else "#FFF6C8"))
        cv.save()
        cv.clipPath(eye, skia.ClipOp.kIntersect, True)
        side = float(h.B[:, 0] @ right)
        gx, gy = x + side * .34 * rx + get("gaze_x") * lr * -rx * .95, y + get("gaze_y") * ry * .95
        pr, E = get("pupil"), R * size
        cv.drawCircle(gx, gy, E * .175 * min(1.15, pr), fill(ik.c(br.pal["iris"])))
        cv.drawCircle(gx, gy + E * .05, E * .13 * min(1.15, pr), fill(mix(ik.c(br.pal["iris"]), "#FFFFFF", .25)))
        cv.drawOval(skia.Rect.MakeXYWH(gx - E * (.055 if slit else .108) * pr, gy - E * (.150 if slit else .108) * pr, E * (.11 if slit else .216) * pr, E * (.30 if slit else .216) * pr), fill("#16101E"))
        cv.drawCircle(gx - E * .055, gy - E * .075, E * .048, fill("#FFFFFF"))
        cv.drawCircle(gx + E * .050, gy + E * .060, E * .022, fill("#FFFFFF", .85))
        if lid < .97:
            top = y - ry * 1.15 + ry * 2.2 * (1 - max(0, lid)) * .98
            sl = tilt * inner * R * .10
            up = skia.Path()
            poly(up, [(x - rx * 1.5, y - ry * 2), (x + rx * 1.5, y - ry * 2), (x + rx * 1.5, top - sl * -1), (x - rx * 1.5, top - sl)])
            cv.drawPath(up, fill(mix(ik.c(skin), "#4A2A4A", .14)))
            cv.drawLine(x - rx * 1.5, top - sl, x + rx * 1.5, top + sl, ink(ik.line(skin), w * 1.25))
        if get("smile") > .6 and lid > .1:
            low = blob(ellipse_pts(x, y + ry * 1.78, rx * 1.7, ry * .95))
            cv.drawPath(low, fill(ik.c(skin)))
            cv.drawPath(low, ink(ik.line(skin), w * .8))
        cv.restore()
        cv.drawPath(eye, ink(ik.line(skin), w))
        if a.rig == "human" or a.clothing == "dress":                           # an upper lash line
            t = ellipse_pts(x, y, rx, ry, rot, 24)
            cv.drawPath(blob([q for q in t if q[1] < y - ry * .25] or t[:2], False), ink(ik.line(br.pal["pattern"]), w * 1.8))
        brow(br, h, lens, a, n, size, s, tilt, get, skin, w, R)


def brow(br, h, lens, a, n, size, s, tilt, get, skin, w, R):
    """A stroke above the eye that follows the skull."""
    lon, lat = math.atan2(n[1], n[0]), math.asin(n[2])
    up_by = (.36 * size + .10) + .16 * get("brow_h") + (get("asym") * .20 if s < 0 else 0)
    sp = .27 * size + .02
    q = [lens(h.on(lon - s * sp, lat + up_by - tilt * .15, 1.04))[0][0], lens(h.on(lon, lat + up_by + .08, 1.05))[0][0], lens(h.on(lon + s * sp, lat + up_by + tilt * .10, 1.04))[0][0]]
    hairy = br.pal["pattern"] if a.hair != "none" else br.pal["nose"]
    br.cv.drawPath(blob(q, False), ink(mix(br.ik.line(skin), hairy, .45), max(w * 1.5, R * (.050 if a.rig == "human" else .068) * a.brow) * (.62 if br.ik.anime else 1)))


def mouth(br, h, lens):
    cv, ik, w, get = br.cv, br.ik, br.w, h.get
    top, low = h.mouth()
    see = float((h.B @ np.array([.94, 0, -.34])) @ lens.toward)
    if see < -.12:
        return
    t, _ = lens(top)
    b, _ = lens(low)
    line = ink(ik.line(br.pal["fur"]), w * 1.35)
    # in profile the far half of the mouth lies behind the muzzle
    n = (top - h.w(np.array(h.muz[0], float))) @ lens.toward
    keep = n > -.02 * h.R if abs(float((h.B[:, 1]) @ lens.toward)) > .35 else np.ones(len(t), bool)
    if keep.sum() < 3:
        return
    t, b = t[keep], b[keep]
    if get("m_open") < .035:
        cv.drawPath(blob(t, False), line)
        return
    path = blob([*t, *b[1:-1][::-1]] if keep.all() else [*t, *b[::-1]])
    cv.drawPath(path, fill("#5A1626"))
    cv.save()
    cv.clipPath(path, skia.ClipOp.kIntersect, True)
    from .draw2d import ellipse_pts
    m, wide, tall = (t.mean(axis=0) + b.mean(axis=0)) / 2, np.ptp(t[:, 0]), abs(float(b[:, 1].max() - t[:, 1].min()))
    if get("m_tongue") > .15 or get("m_open") > .5:
        cv.drawPath(blob(ellipse_pts(m[0], b[:, 1].max() - tall * .10, wide * .32, tall * .34)), fill("#E8636F"))
    if get("m_teeth") > .12 or get("m_open") > .55:
        hgt = tall * min(.42, .22 + .3 * get("m_teeth"))
        cv.drawPath(blob([*t, *(t + (0, hgt))[::-1]]), fill("#FFFDF2"))
        if h.a.species in ("lion", "tiger", "leopard", "fox", "wolf", "cat", "dog", "bear") and get("m_open") > .3:
            for q in (len(t) // 5, len(t) - 1 - len(t) // 5):
                p = skia.Path()
                poly(p, [t[q] + (-wide * .05, 0), t[q] + (wide * .05, 0), t[q] + (0, hgt * 1.9)])
                cv.drawPath(p, fill("#FFFDF2"))
    cv.restore()
    cv.drawPath(path, line)


def glasses(br, h, lens, k):
    from .draw2d import ellipse_pts
    R, pts = h.R * k, []
    for s in (1, -1):
        p, n, size = h.eye(s)
        see = float((h.B @ n) @ lens.toward)
        c = lens(h.w((p - h.c) @ h.B / h.R * 1.14))[0][0]
        pts.append(c)
        if see > .1:
            br.cv.drawPath(blob(ellipse_pts(*c, R * .34 * size * max(.35, see), R * .38 * size)), ink("#2A2433", br.w * 1.5))
    br.cv.drawLine(*map(float, pts[0] * .62 + pts[1] * .38), *map(float, pts[0] * .38 + pts[1] * .62), ink("#2A2433", br.w * 1.5))


__all__ = ["draw_creature", "rgb"]
