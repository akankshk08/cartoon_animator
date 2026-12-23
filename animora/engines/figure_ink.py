"""Inks the drawn figures: shapes that touch melt into one outline, light falls on the whole body, and a line is kept only
where one form really passes in front of another."""
from __future__ import annotations
import math
import numpy as np
import skia
from . import anatomy as A, figure2d
from .anatomy import tube
from .anatomy_head import colours, hairline, head_parts
from .creature2d import Brush, Lens, eyes, glasses, mark_path, mouth, patch_path, shine, silhouette
from .draw2d import Ink, blob, fill, ink, mix
from .skeleton import J, Dims

SHUT = {"long", "jaw", "serpent"}            # snouts that are one form with the skull


def melt(s: float) -> skia.ImageFilter:
    """Blurs and sharpens again: corners and seams between shapes become short curves, everything else stays where it is."""
    k = max(1.2, 2.5 * s)
    m = [1, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 0, k, .5 - .5 * k]
    return skia.ImageFilters.ColorFilter(skia.ColorFilters.Matrix(m), skia.ImageFilters.Blur(s, s))


def fade(p, q, a=0.0, b=1.0) -> skia.Paint | None:
    """Alpha a at page point p, rising to b at q."""
    if np.hypot(*(np.subtract(q, p))) < 2:
        return None
    c = lambda v: skia.Color(255, 255, 255, int(255 * v))
    return skia.Paint(Shader=skia.GradientShader.MakeLinear([skia.Point(*map(float, p)), skia.Point(*map(float, q))], [c(a), c(b)]), BlendMode=skia.BlendMode.kDstIn)


def grown(p, length) -> skia.Paint | None:
    """A limb that grows out of the body at p: nothing there, a full line from most of its upper half on. Round, so a hand that folds back stays drawn."""
    if length < 4:
        return None
    return skia.Paint(Shader=skia.GradientShader.MakeRadial(skia.Point(*map(float, p)), length * .75, [skia.Color(255, 255, 255, 0), skia.Color(255, 255, 255, 255)], [.14, 1]), BlendMode=skia.BlendMode.kDstIn)


class Pen(Brush):
    def __init__(self, cv, ik: Ink, w, scale, pal, soft):
        super().__init__(cv, ik, w, scale, pal)
        self.soft = max(.45, soft)
        self.night = mix((.80, .74, .84), "#FFFFFF", 0) if not ik.anime else (.72, .68, .86)

    def box(self, paths, more=0.0):
        r = skia.Rect.MakeEmpty()
        for q in paths:
            r.join(q.getBounds())
        e = 3 * self.w + 4 * self.soft + 4 + more
        return r.makeOutset(e, e)

    def outline(self, items, box, alpha=None):
        """One line round everything, a little heavier than the shapes themselves."""
        cv, s = self.cv, self.soft
        if alpha is not None:
            cv.saveLayer(box, skia.Paint())
        cv.saveLayer(box, skia.Paint(ImageFilter=melt(s)))
        for p, q in items:
            ln = getattr(p, "line", 1.0)
            c = self.ik.line(self.pal.get(p.colour, p.colour))
            cv.drawPath(q, ink(c, 2 * self.w * max(ln, .15)))
            cv.drawPath(q, fill(c))
        cv.restore()
        if alpha is not None:
            cv.drawRect(box, alpha)
            cv.restore()

    def shadow(self, paths, r, box, clip=None, dim=None, strength=1.0):
        """Shade on the side away from the light, over whatever colours are already there."""
        cv, s = self.cv, r * self.k
        cv.save()
        if clip is not None:
            cv.clipPath(clip, skia.ClipOp.kIntersect, True)
        cv.saveLayer(box, skia.Paint(BlendMode=skia.BlendMode.kMultiply))
        tone = mix(mix(self.night, self.ik.shade, .12 if not self.ik.anime else .06), "#FFFFFF", 1 - strength)
        cv.drawRect(box, fill(tone))
        cv.saveLayer(box, skia.Paint(ImageFilter=melt(self.soft * 1.6)))
        cv.translate(self.ik.dir[0] * s * .46, self.ik.dir[1] * s * .36)
        for q in paths:
            cv.drawPath(q, fill("#FFFFFF"))
        cv.restore()
        if dim is not None:
            cv.saveLayer(box, skia.Paint())
            cv.drawRect(box, fill("#FFFFFF"))
            cv.drawRect(box, dim)
            cv.restore()
        cv.restore()
        cv.restore()

    def mass(self, items, far=0.0, alpha=None, r=None, over=(), extra=(), plain=False):
        """items: (part, path) that become one form. over: called with this pen before the shape is cut out, to paint on it.
        extra: shapes that only take part in the outline and the cut (the back of a head that sits on this body)."""
        solid = [(p, q) for p, q in items if not getattr(p, "on", "") and not isinstance(p, (A.Mark, A.Patch))]
        if not solid:
            return
        cv, paint, shape = self.cv, [x for x in items if x not in solid], [*solid, *extra]
        box = self.box([q for _, q in shape])
        self.outline(shape, box, alpha)
        cv.saveLayer(box, skia.Paint())
        for wide in (True, False):
            for p, q in shape:
                c = self.c(p.colour, far)
                if wide:
                    cv.drawPath(q, ink(c, 5 * self.soft + 2))
                else:
                    cv.drawPath(q, fill(c))
                    for o, oq in paint:
                        if o.on == p.name and oq is not None:
                            self.painted(o, oq, q, far)
        if not plain:
            self.shadow([q for _, q in shape], r or max(float(np.max(p.r)) if hasattr(p, "r") else .05 for p, _ in solid), box)
        for f in over:
            f()
        cv.saveLayer(box, skia.Paint(BlendMode=skia.BlendMode.kDstIn, ImageFilter=melt(self.soft)))
        for p, q in shape:
            cv.drawPath(q, fill("#FFFFFF"))
        cv.restore()
        cv.restore()

    def painted(self, o, oq, on, far):
        """A lighter belly or a stripe: it lies on the shape, spreads into its rounded seams and has no line of its own."""
        cv = self.cv
        if isinstance(o, (A.Mark, A.Patch)):
            cv.drawPath(oq, fill(self.c(o.colour, far)))
            return
        b = oq.getBounds().makeOutset(4 * self.soft, 4 * self.soft)
        cv.saveLayer(b, skia.Paint(ImageFilter=melt(self.soft * 1.5)))
        cv.drawPath(oq, fill(self.c(o.colour, far)))
        cv.restore()

    def seam(self, q, p0, p1, colour, strength=.9):
        """The part of an outline that shows one form in front of another: nothing at p0, a full line at p1."""
        cv, box = self.cv, self.box([q])
        a = fade(p0, p1)
        cv.saveLayer(box, skia.Paint())
        cv.saveLayer(box, skia.Paint(ImageFilter=melt(self.soft)))
        cv.drawPath(q, fill("#000000"))
        cv.restore()
        edge = skia.Paint(BlendMode=skia.BlendMode.kDstOut, ImageFilter=melt(self.soft))      # the shape less a slightly smaller self
        cv.saveLayer(box, edge)
        cv.drawPath(shrunk(q, self.w * 1.15), fill("#000000"))
        cv.restore()
        cv.drawRect(box, skia.Paint(Color=fill(self.ik.line(self.pal.get(colour, colour)), strength).getColor(), BlendMode=skia.BlendMode.kSrcIn))
        if a is not None:
            cv.drawRect(box, a)
        cv.restore()


def shrunk(q, by) -> skia.Path:
    """The path without a band of this width along its edge."""
    band = skia.Path()
    skia.Paint(Style=skia.Paint.kStroke_Style, StrokeWidth=2 * by, StrokeJoin=skia.Paint.kRound_Join).getFillPath(q, band)
    try:
        return skia.Op(q, band, skia.PathOp.kDifference_PathOp) or q
    except RuntimeError:
        return q


def draw_figure(cv, ch, act, i, cam, ci, ik: Ink, H, cam_yaw):
    """Same contract as draw_creature: draws the body and returns a function for what belongs in front of a held object."""
    d, lens, pal, a = Dims(ch), Lens(cam, ci, H), colours(ch), ch.appearance
    parts = figure2d.shapes(ch, act, i)
    head, hp = head_parts(ch, act, i)
    hp = figure2d.pressed(hp, act, i, head.R)
    chest = act.joints[i, J["chest"]]
    k = .5 / math.tan(math.radians(cam.fov[ci]) / 2) / max(.2, float(lens(chest)[1][0])) * H
    w = max(1.0, min(H * .0052, k * d.H * .0080)) * (.74 if ik.anime else 1)
    pen = Pen(cv, ik, w, k, pal, min(.30 * d.limb, .10 * d.girth) * k)
    shape = lambda p: (p, mark_path(p, lens) if isinstance(p, A.Mark) else patch_path(p, lens) if isinstance(p, A.Patch) else silhouette(p, lens))
    page = lambda p: lens(p)[0][0]
    groups: dict[str, list] = {}
    for p in parts:
        groups.setdefault(p.group, []).append(shape(p))
    named = {p.name: p for p in parts if not isinstance(p, A.Mark)}
    fwd = np.array([math.cos(act.yaw[i]), math.sin(act.yaw[i]), 0])
    face_on = float(fwd @ lens.toward)
    side_on = float(np.array([-fwd[1], fwd[0], 0]) @ lens.toward)

    def nearness(g, v):
        """Four legs: the camera's side of the body first; seen end-on, the front or the hind pair."""
        if d.family == "quad" and g.startswith("leg"):
            f = int(g[3:])
            s = (1 if f % 2 == 0 else -1) * side_on
            return (s if abs(s) > .30 else (1 if f >= 2 else -1) * face_on) * d.H
        p = next(q for q, _ in v if not isinstance(q, (A.Mark, A.Patch)))
        c = p.pts.reshape(-1, 3).mean(axis=0) if isinstance(p, A.Sheet) else p.path.mean(axis=0)
        return float((c - chest) @ lens.toward)
    limbs = sorted(((nearness(g, v), g) for g, v in groups.items() if g not in ("body", "over", "behind", "skirt")))
    edge = -.02 * d.H if d.family == "quad" else 0.0
    tail_first = face_on > -.25

    def tail():
        t = groups.get("behind", [])
        for j, (p, _) in enumerate(t):                                         # it starts inside the body, so no gap opens when the body is slim
            if p.name == "tail" and len(p.path) > 1:
                away = p.path[0] - p.path[1]
                q = A.Part(p.name, np.concatenate([p.path[0] + away / max(1e-6, np.linalg.norm(away)) * d.girth * np.array([[.55], [.25]]), p.path]), np.concatenate([p.r[:1], p.r[:1], p.r]), p.colour, up=p.up, group=p.group)
                t[j] = (q, silhouette(q, lens))
        tip = [x for x in t if x[0].name == "tail_tip"]
        for p, _ in tip:                                                       # the coloured tip is part of the tail, not a cap on it
            p.on = "tail" if a.tail == "brush" else ""
        if t:                                                                  # a thin tail keeps its curl
            soft, pen.soft = pen.soft, max(.45, min(pen.soft, .4 * float(np.median(t[0][0].r)) * k))
            pen.mass(t)
            pen.soft = soft
    if tail_first:
        tail()
    late = []
    for z, g in limbs:
        if z < edge:
            pen.mass(groups[g], far=1.0 if abs(face_on) < .75 else .4)
        else:
            late.append(g)
    arms = [g for g in late if g.startswith(("arm", "wing"))]
    legs = [g for g in late if g not in arms]
    behind = float((head.c - act.joints[i, J["neck"]]) @ lens.toward) < -.25 * d.head and face_on < -.5
    h = lambda nape: draw_head(pen, ch, act, i, head, hp, lens, shape, k, nape)
    if behind:
        h(None)
    trunk = groups.get("body", [])
    # the back of the head and the near shoulders share the outline of the body
    skull = next((p, silhouette(p, lens)) for p in hp if getattr(p, "name", "") == "skull")
    covered = a.hair not in ("none", "crest", "spiky", "curly")
    extra = [] if covered else [skull]
    extra += [x for g in arms for x in groups[g] if x[0].name.startswith(("arm", "sleeve"))]

    def limb(g):
        """A near leg is painted on the body: its line and shade fade out where it grows from the haunch."""
        items = [x for x in groups[g] if not isinstance(x[0], A.Mark)]
        p = named[g]
        root, knee, foot = page(p.path[0]), page(p.path[len(p.path) // 2]), page(p.path[-1])
        up = root + (knee - root) * .10
        whole = skia.Path()
        for _, q in items:
            whole.addPath(q)
        for o, q in groups[g]:
            if o.name == g or not getattr(o, "on", ""):
                cv.drawPath(q, fill(pen.c(o.colour)))
            elif q is not None:
                cv.save()
                cv.clipPath(next(y for x, y in items if x.name == o.on), skia.ClipOp.kIntersect, True)
                pen.painted(o, q, None, 0)
                cv.restore()
        r = float(p.r[len(p.r) // 2:].max()) * 1.15
        dim = fade(up, knee, 1.0, 0.0)
        pen.shadow([q for _, q in items], r, pen.box([whole]), whole, dim)
        pen.seam(union([q for _, q in items]), up, root + (foot - root) * .42, p.colour, .75)
    body = [*trunk, *[x for g in legs for x in groups[g] if not getattr(x[0], "on", "") and not isinstance(x[0], A.Mark)]]
    r = float(named["trunk"].r.max()) * (.9 if d.family == "snake" else .62 if a.rig == "human" else .72)
    order = [x for x in trunk if x[0].name == "neck"] + [x for x in trunk if x[0].name != "neck"]
    order = order if d.family != "biped" or d.lean > .5 else [x for x in body if x[0].name != "neck" and x in trunk][:1] + [x for x in trunk if x[0].name not in ("trunk",)]
    pen.mass([*order, *[x for x in body if x not in trunk]], r=r, over=[lambda g=g: limb(g) for g in legs], extra=extra)
    if "skirt" in groups:
        pen.mass([*[x for x in trunk if x[0].name == "shirt"], *groups["skirt"]], r=r)
        folds(pen, groups["skirt"], lens)
    if not tail_first:
        tail()
    if "over" in groups:
        pen.mass(groups["over"])
    if behind and not covered:                                                  # seen from the back only the ears lie in front of the neck
        draw_ears(pen, head, [shape(p) for p in hp if p.group == "ear"], lens, True)
    if not behind:
        nape = None
        if not covered:
            back, chin = page(head.w((-.62, 0, -.62))), page(head.w((.10, 0, -.98)))
            nape = fade(back, chin) if np.hypot(*(chin - back)) > .30 * head.R * k else None
        h(nape)

    def front():
        for g in arms:
            p = named.get(g) or named.get("wingbone" + g[4:]) or groups[g][0][0]
            q = p.path if hasattr(p, "path") else p.pts.reshape(-1, 3)
            a0, a1 = page(q[0]), page(q[len(q) // 2])
            pen.mass(groups[g], alpha=grown(a0, float(np.hypot(*(a1 - a0)))) if not covered or a.rig == "human" else None)
            if g.startswith("wing"):
                quills(pen, [x for x in groups[g] if x[0].name.startswith("feather")], lens)
            creases(pen, [x[0] for x in groups[g] if x[0].name.startswith("finger")], lens)
            if f"sleeve{g[3:]}" in named:
                cuff(pen, named[f"sleeve{g[3:]}"], lens)
    return front


def creases(pen, fingers, lens):
    """Short lines between the fingers of a hand at work. A resting hand is drawn as one soft shape and has none."""
    if len(fingers) < 4:
        return
    rows = [lens(p.path)[0] for p in fingers]
    n = len(rows[0])
    for a, b in ((rows[0], rows[1]), (rows[1], rows[2])):
        gap = np.linalg.norm(a - b, axis=1)
        mid = ((a + b) / 2)[n // 3:]
        if gap[-1] < 2.2 * pen.w:                                # too small or seen from the side: a line would only be dirt
            continue
        path = skia.Path()
        path.moveTo(*mid[0])
        for p in mid[1:]:
            path.lineTo(*p)
        pen.cv.drawPath(path, ink(pen.ik.line(pen.pal.get(fingers[0].colour, fingers[0].colour)), max(1.0, pen.w * .8)))


def union(paths) -> skia.Path:
    out = skia.Path()
    out.setFillType(skia.PathFillType.kWinding)
    for q in paths:
        out.addPath(q)
    try:
        return skia.Simplify(out) or out
    except RuntimeError:
        return out


def cuff(pen, p, lens):
    """The hem of a sleeve: a line across the arm where the cloth ends."""
    t, a, b = A.frames(p.path, p.up)
    n = max(range(len(p.path)), key=lambda q: (float(p.r[q, 0]) > .5 * float(p.r[:, 0].max()), q))
    f = np.linspace(0, 2 * math.pi, 25)
    ring = p.path[n] + np.outer(np.cos(f), a[n]) * p.r[n, 0] + np.outer(np.sin(f), b[n]) * p.r[n, 1]
    see = (ring - p.path[n]) @ lens.toward
    k = int(np.argmin(see))
    order = [(k + q) % 24 for q in range(5, 20)]
    q, _ = lens(ring[order])
    pen.cv.drawPath(blob(q, False), ink(pen.ik.line(pen.pal[p.colour]), pen.w * .9, .8))


def folds(pen, items, lens):
    """Two or three soft lines from the waist, where the cloth really turns."""
    for p, _ in items:
        if not isinstance(p, A.Sheet):
            continue
        n = p.pts.shape[1] - 1
        out = p.pts[-1, :n] - p.pts[-1, :n].mean(axis=0)
        out[:, 2] = 0
        out /= np.maximum(1e-6, np.linalg.norm(out, axis=1))[:, None]
        for c in range(1, n, 3):
            if float(out[c] @ lens.toward) > .45:
                q, _ = lens(p.pts[len(p.pts) // 3:, c])
                pen.cv.drawPath(blob(q, False), ink(pen.ik.dark(pen.pal[p.colour], .6), pen.w * .9, .55))


def quills(pen, items, lens):
    for p, _ in items[1:]:
        q, _ = lens(p.path[1:-1])
        pen.cv.drawPath(blob(q, False), ink(pen.ik.line(pen.pal[p.colour]), pen.w * .7, .45))


def draw_head(pen: Pen, ch, act, i, h, parts, lens, shape, k, nape):
    cv, ik, w, a = pen.cv, pen.ik, pen.w, ch.appearance
    toward = lens.toward @ h.B                                                  # camera direction in head axes
    facing, across = float(toward[0]), float(toward[1])
    soft, pen.soft = pen.soft, max(.45, .055 * h.R * k)
    named: dict[str, list] = {}
    parts, open_ = reshape(h, parts), h.open > .04
    for p in parts:
        named.setdefault(p.group, []).append(shape(p))
    page = lambda p: lens(p)[0][0]
    mane = named.get("mane", [])
    ruff = [x for x in mane if x[0].name.startswith("ruff")]
    mane = [x for x in mane if x not in ruff]
    if mane and facing > -.35:
        pen.mass(mane)
    near_ears = draw_ears(pen, h, named.get("ear", []), lens)
    group = named["head"]
    whisk = [x for x in group if x[0].name.startswith("whisker")]
    marks = [x for x in group if isinstance(x[0], (A.Mark, A.Patch))]
    solid = {p.name: (p, q) for p, q in group if x_solid(p)}
    take = lambda *names: [solid[n] for n in names if n in solid]
    paints = [x for x in group if not isinstance(x[0], (A.Mark, A.Patch)) and getattr(x[0], "on", "")]
    skull, snout = solid["skull"], a.snout
    away = facing < -.15                                                        # the muzzle is behind the skull
    form = take("skull", "jawbone", "chinbone", "cheekbone1", "cheekbone-1", "noseform", *(["bump1", "bump-1"]))
    late = []
    if snout in SHUT:
        if away:
            pen.mass([*take("jaw"), *take("snout")])
        else:
            form += take("snout")
    elif snout == "pig":
        if away:
            pen.mass(take("snout", "chin"))
        else:
            form = [*take("chin"), *form, *take("snout")]
            late = [take("disc"), [x for x in group if x[0].name.startswith("nostril")]]
    elif snout in ("button", "short"):
        if not away:
            form += take("muzzle", "bridge")
    trunk = take("trunk_nose")
    if trunk and away:
        pen.mass(trunk)
    # light and line for the whole face at once
    if a.rig != "human" and ruff:
        for s in (1, -1):
            r_ = [x for x in ruff if x[0].name.startswith(f"ruff{s}") and (x[0].name[4:].startswith("-")) == (s < 0)]
            if r_ and s * across < .5:
                pen.mass(r_)
    pen.mass([*form, *paints, *marks], r=h.R * .92, alpha=nape)
    if snout in SHUT and not away:
        lower_jaw(pen, h, lens, solid, [x for x in group if x[0].name.startswith("fork")], open_)
    for s in (1, -1):
        r_ = [x for x in ruff if (x[0].name[4:].startswith("-")) == (s < 0)]
        if r_ and s * across >= .5:                                             # the near cheek tuft lies on the cheek
            e = r_[0][0]
            pen.mass(r_, alpha=fade(page(e.path[0]), page(e.path[len(e.path) // 2])))
    for x in late:
        if x:
            pen.mass(x)
    if trunk and not away:
        pen.mass(take("jaw"))
        pen.mass(trunk, alpha=fade(page(trunk[0][0].path[0]), page(trunk[0][0].path[3])))
        pen.mass([x for x in group if x[0].name.startswith("tusk")])
    if snout == "beak" and not away:
        pen.mass(take("jaw"))
        if open_:
            pen.mass(take("mouth_in"), plain=True)
        pen.mass(take("snout"))
    if facing > -.45:
        block = None
        if snout in SHUT | {"pig"} and not away and "snout" in solid and abs(across) > .12:      # a long nose hides part of the far eye
            block = -1 if across > 0 else 1
        cv.save()
        if block:
            b = solid["snout"][1]
            cv.save()
            cv.clipPath(b, skia.ClipOp.kDifference, True)
            eyes(pen, h, lens, k, only=block)
            cv.restore()
            eyes(pen, h, lens, k, only=-block)
        else:
            eyes(pen, h, lens, k)
        cv.restore()
    if snout in SHUT and not away:
        for p, q in group:
            if p.name.startswith("ridge"):
                pen.mass([(p, q)])
            elif p.name.startswith("nostril") and float((p.path.mean(axis=0) - solid["snout"][0].path[-4]) @ lens.toward) > 0:
                cv.drawPath(q, fill(ik.dark(pen.pal["fur"], .8)))
            elif (p.name.startswith("tooth") or (open_ and p.name.startswith("fang") and snout == "serpent")) and float((p.path[0] - solid["snout"][0].path[-6]) @ lens.toward) > -.10 * h.R:
                cv.drawPath(q, fill(pen.c(p.colour)))
                cv.drawPath(q, ink(ik.line(pen.pal[p.colour]), w * .6))
    if h.muz and facing > -.3:
        mouth(pen, h, lens)
    for x in take("nose"):
        if not away and a.rig != "human":
            pen.mass([x])
    for p, q in whisk:
        pts, _ = lens(p.path)
        cv.drawPath(blob(pts, False), ink(pen.c("whisker"), max(1, w * .7), .8))
    nose = next((solid[n][0] for n in ("disc", "nose") if n in solid), None)
    if nose is not None and facing > -.1 and snout not in ("jaw", "serpent", "beak") and a.rig != "human":
        c = page(nose.path.mean(axis=0) + h.B[:, 2] * h.R * .045 + lens.toward * h.R * .1)
        r = float(nose.r.max()) * k * (.6 if snout == "pig" else 1)
        cv.drawOval(skia.Rect.MakeXYWH(c[0] - r * .55, c[1] - r * .42, r * .55, r * .30), fill("#FFFFFF", .6))
    near_ears()
    if mane and facing <= -.35:
        pen.mass(mane)
    over = [x for x in named.get("over", []) if facing > -.5 or float((x[0].path.mean(axis=0) - h.c) @ lens.toward) > 0]
    if over:
        pen.mass(over)
    if a.hair in ("short", "long", "bun") and ik.anime:
        shine(pen, h, lens)
    if a.glasses and facing > -.1:
        glasses(pen, h, lens, k)
    pen.soft = soft


def draw_ears(pen, h, items, lens, both=False):
    """Draws the ears behind the skull and returns a function for those in front of it."""
    toward = lens.toward @ h.B
    ears: dict[int, list] = {}
    for p, q in items:
        ears.setdefault(1 if p.name.endswith("1") and not p.name.endswith("-1") else -1, []).append((p, q))
    far = [] if both else [s for s in ears if s * toward[1] < -.12 or (toward[0] > .55 and h.a.ears != "flop")]

    def draw(those, grown):
        for s in those:
            e = next((p for p, _ in ears[s] if p.name.startswith("ear")), ears[s][0][0])
            a0, a1 = (lens(v)[0][0] for v in (e.path[0], e.path[-1]))
            wide = np.linalg.norm(e.path[-1] - e.path[0]) * float(e.r.max()) > .8 * h.R ** 2      # a big sail of an ear keeps its whole outline
            pen.mass(ears[s], alpha=fade(a0 + (a1 - a0) * .12, a0 + (a1 - a0) * .45) if grown and not wide else None)
    draw(far, False)
    near = lambda: draw([s for s in ears if s not in far], True)
    return near() if both else near


def x_solid(p) -> bool:
    return not isinstance(p, (A.Mark, A.Patch)) and not getattr(p, "on", "") and not p.name.startswith("whisker")


def lower_jaw(pen, h, lens, solid, fork, open_):
    """The jaw hangs in front of the throat and behind the snout, so the edge of the snout is the lip."""
    cv, page = pen.cv, lambda p: lens(p)[0][0]
    p, q = solid.get("snout", (None, skia.Path()))                 # a face without a snout has nothing that covers the jaw
    if p is not None:
        m = int(len(p.path) * (.10 + .48 * abs(float(h.B[:, 0] @ lens.toward)) ** 1.5))      # head-on, only the front of the snout covers the jaw
        q = silhouette(A.Part("lip", p.path[m:], p.r[m:], p.colour, up=p.up), lens)
    box = pen.box([q, *[solid[n][1] for n in ("jaw", "mouth_in", "tongue") if n in solid]])
    cv.saveLayer(box, skia.Paint())
    if "jaw" in solid:
        j = solid["jaw"][0]
        a, b = page(j.path[0]), page(j.path[-1])
        pen.mass([solid["jaw"]], alpha=fade(a + (b - a) * .15, a + (b - a) * .45))
    if open_:
        for n in ("mouth_in", "tongue"):
            if n in solid:
                pen.mass([solid[n]], plain=True)
        for x in fork:
            pen.mass([x])
    cv.saveLayer(box, skia.Paint(BlendMode=skia.BlendMode.kDstOut, ImageFilter=melt(pen.soft)))
    cv.drawPath(q, fill("#000000"))
    cv.restore()
    cv.restore()
    if p is None:
        return
    k = len(p.path) - 5
    c, low = page(p.path[k]), page(p.path[k] - h.B[:, 2] * p.r[k, 1])
    root, tip = page(p.path[2]), page(p.path[-1])
    cv.saveLayer(box, skia.Paint())
    pen.seam(union([q]), c + (low - c) * .1, c + (low - c) * .8, p.colour, 1)
    a = fade(root + (tip - root) * .22, root + (tip - root) * .45)
    if a is not None and np.hypot(*(tip - root)) > .5 * h.R * pen.k:
        cv.drawRect(box, a)
    cv.restore()
    smile = h.get("smile")
    s = 1 if float(h.B[:, 1] @ lens.toward) >= 0 else -1
    if h.a.snout == "long" and abs(float(h.B[:, 1] @ lens.toward)) > .25 and smile > .1:                 # the corner of the mouth climbs the cheek
        t, a_, b_ = A.frames(p.path, p.up)
        m = int(len(p.path) * .38)
        v = p.path[m] + a_[m] * s * p.r[m, 0] * .80 - h.B[:, 2] * p.r[m, 1] * .70
        pts = [page(v + h.B[:, 0] * h.R * x + h.B[:, 2] * h.R * z * smile) for x, z in ((.16, -.03), (.02, .03), (-.10, .13))]
        cv.drawPath(blob(pts, False), ink(pen.ik.line(pen.pal["fur"]), pen.w * 1.1))


def reshape(h, parts) -> list:
    """Muzzles and faces as drawn forms. Positions of eyes, mouth and hinges stay those of anatomy_head."""
    a, R, w, up = h.a, h.R, h.w, h.B[:, 2]
    T = lambda name, pts, r, colour, n=14, **k: tube(name, w(np.asarray(pts, float)), np.array(r) * R, colour, n, up=k.pop("up", up), **{"group": "head", **k})
    O = lambda name, c, size, colour, **k: A.ball(name, w(c), h.B, np.array(size) * R, colour, **{"group": "head", **k})
    by = {p.name: p for p in parts}
    new, gone = [], set()
    if a.snout == "human":
        op = h.open * .10
        new = [T("jawbone", [(-.10, 0, -.34), (.24, 0, -.56 - op * .5), (.52, 0, -.76 - op)], [.78, .68, .36], "fur", 14, wide=.96, tall=.78),
               O("chinbone", (.62, 0, -.86 - op), (.26, .28, .18), "fur"),
               T("noseform", [(.92, 0, .02), (1.01, 0, -.12), (1.05, 0, -.21), (.94, 0, -.27)], [.05, .08, .085, .06], "fur", 9)]
        gone = {"nose"}
    elif a.snout == "long" and a.species != "elephant":
        horse = a.species in ("horse", "deer", "cow")
        tip = np.array((1.72, 0, -.34 if horse else -.26))
        new = [T("snout", [(-.05, 0, -.16), (.55, 0, -.17), (1.02, 0, -.20), (1.42, 0, tip[2] + .02), tip], [.84, .66, .42, .30, .20] if not horse else [.86, .70, .50, .42, .36], "fur", 20, wide=.98, tall=.84)]
        for s in (1, -1):                                                       # the light cheek runs from under the eye to the nose
            new.append(T(f"mask{s}", [(-.10, s * .86, -.44), (.40, s * .60, -.46), (.95, s * .28, -.38), (1.45, s * .06, -.38)], [.30, .36, .28, .17], "belly" if not horse else "fur", 14, on="snout"))
            new.append(T(f"mask_b{s}", [(-.10, s * .86, -.44), (.40, s * .60, -.46), (.70, s * .44, -.42)], [.30, .36, .32], "belly" if not horse else "fur", 10, on="skull"))
        gone = {"cheeks", "snout"}
    elif a.snout == "pig":
        new = [T("snout", [(.10, 0, -.18), (.62, 0, -.17), (1.02, 0, -.14), (1.38, 0, -.12)], [.74, .60, .43, .36], "fur", 16, wide=1.0, tall=.90, ends=(1, .22))]
        gone = {"snout"}
        by["chin"].colour = "fur"
    elif a.snout == "jaw":
        new = [T("snout", [(-.10, 0, .04), (.55, 0, .02), (1.10, 0, .00), (1.62, 0, .00), (1.96, 0, -.08)], [.92, .70, .53, .42, .28], "fur", 20, wide=1.0, tall=.72)]
        gone = {"snout"} | {n for n in by if n.startswith("tooth") and n[-1] not in "135"}      # three good teeth read better than a comb
        lip = new[0]
        for n, p in by.items():
            if n.startswith("tooth"):
                x = {"1": 1.12, "3": 1.45, "5": 1.74}.get(n[-1], 1.0)
                m = int(np.argmin(np.abs((lip.path - h.c) @ h.B[:, 0] / R - x)))
                s_ = 1 if not n.startswith("tooth-") else -1
                at = lip.path[m] + h.B[:, 1] * s_ * lip.r[m, 0] * .62 - up * lip.r[m, 1] * .72
                p.path = at + np.outer(np.linspace(0, 1, len(p.path)), -up * R * .17)
                p.r = np.outer(np.linspace(1, .12, len(p.path)), (R * .062, R * .062))
            elif n.startswith("ridge"):
                p.r = p.r * .86
    elif a.snout == "serpent":
        for n, p in by.items():
            if n.startswith("fang"):
                p.path = p.path - up * R * .10
        new = [T("snout", [(-.30, 0, .00), (.45, 0, -.03), (1.05, 0, -.05), (1.42, 0, -.09)], [1.0, .84, .56, .30], "fur", 18, tall=.58)]
        gone = {"snout"}
    elif a.snout == "short":
        new = [T("bridge", [(.20, 0, .30), (.72, 0, .16), (1.02, 0, -.08)], [.42, .30, .20], "fur", 12)]
        gone = {"bridge"}
    if a.hair in ("short", "long", "bun"):                                      # hair down to the ears at the side, and a fringe that lies on the forehead
        new.append(hairline(h, .62 if a.hair == "long" else .40))
        gone.add("scalp")
        for q, (y0, y1, z1) in enumerate(((.12, .74, .22), (-.05, .32, .36), (-.12, -.28, .36), (-.18, -.72, .20))):
            new.append(T(f"fringe{q}", [(.22, y0, .96), (.72, (y0 + y1) / 2, .76), (.99 - abs(y1) * .42, y1, z1)], [.17, .19, .04], "pattern", 10, group="over", up=up))
            gone.add(f"fringe{q}")
    return [p for p in parts if p.name not in gone] + new


__all__ = ["draw_figure", "np", "Pen"]
