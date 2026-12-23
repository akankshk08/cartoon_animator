"""Objects in the 2D style. Coordinates are in units of the object's radius, y down."""
from __future__ import annotations
import math
import cv2
import numpy as np
import skia
from .draw2d import blob, col, fill, form, ink, mix
from .physics import TALL
from .skeleton import LOG, LOG_TURN

CIRCLE = [(math.cos(q), math.sin(q)) for q in np.linspace(0, 2 * math.pi, 12, endpoint=False)]
MANGO = ((-.98, .10), (-.72, -.62), (-.05, -.88), (.72, -.62), (1.06, .02), (.80, .62), (.10, .90), (-.68, .72))
APPLE = ((-.95, -.10), (-.68, -.74), (0, -.62), (.68, -.74), (.95, -.10), (.62, .72), (0, .82), (-.62, .72))
EGG = ((-.78, .22), (-.58, -.48), (0, -1.0), (.58, -.48), (.78, .22), (.46, .84), (0, .98), (-.46, .84))
ROCK = ((-1, .30), (-.86, -.38), (-.40, -.84), (.22, -.92), (.78, -.52), (1.0, .10), (.80, .72), (.05, .92), (-.72, .80))


def draw_prop(cv, pg, scene, pid, pr, i, ik, H):
    p = next(q for q in scene.props if q.id == pid)
    x, y, k, d = pg.at(*pr["pos"][i])
    gone = float(pr["gone"][i])
    if d < .3 or gone >= 1:
        return
    r, w = p.size * k, max(1.0, H * .0045)
    a = float(pr["roll"][i]) * math.cos(float(pr["axis"][i]))
    c, s = math.cos(a), math.sin(a)
    rot = lambda u, v: (x + (u * c - v * s) * r, y + (u * s + v * c) * r)
    skin = blob
    flat = lambda pts: _poly([rot(*q) for q in pts])
    soft = lambda pts: skin([rot(*q) for q in pts])
    paint = lambda path, colour, scale=1.0, k_=1.0: form(cv, path, colour, ik, w * k_, r * scale)
    tall = TALL.get(p.kind, 1.0)
    pen = lambda colour, width: ink(ik.c(colour), max(w, r * width))

    if gone > 0:                                        # bites are taken out of the side
        cv.saveLayer()
    if p.kind in ("mango", "apple"):
        shape = MANGO if p.kind == "mango" else APPLE
        cv.drawLine(*rot(-.05, -.70), *rot(-.08, -1.14), pen("#6B4226", .14))
        paint(soft(shape), p.colour)
        if p.kind == "mango":
            cv.save()
            cv.clipPath(soft(shape), skia.ClipOp.kIntersect, True)
            cv.drawPath(soft(((.3, -.9), (1.2, -.8), (1.2, .4), (.7, .0))), fill("#E4572E", .42))
            cv.restore()
        paint(soft(((-.06, -1.02), (.30, -1.42), (.86, -1.30), (.42, -1.02))), "#5FB04A", .3, .9)
        glint(cv, x - r * .38, y - r * .42, r)
    elif p.kind == "ball":
        paint(soft(CIRCLE), p.colour)
        cv.drawPath(blob([rot(-.95, 0), rot(0, .32), rot(.95, 0)], False), ink(ik.c("#FFFFFF"), r * .20))
        glint(cv, x - r * .38, y - r * .48, r)
    elif p.kind == "box":
        paint(flat(((-1, -1), (1, -1), (1, 1), (-1, 1))), p.colour)
        for a0, b0 in (((-1, -.72), (1, -.72)), ((-1, .72), (1, .72)), ((-.72, -.72), (-.72, .72)), ((.72, -.72), (.72, .72)), ((-.72, .66), (.72, -.66))):
            cv.drawLine(*rot(*a0), *rot(*b0), ink(ik.line(p.colour), w * .9))
    elif p.kind == "book":
        paint(flat(((-1, -tall), (1, -tall), (1, tall), (-1, tall))), p.colour)
        paint(flat(((-.86, -tall * .55), (1.0, -tall * .55), (1.0, tall * .55), (-.86, tall * .55))), "#FBF3DF", .3, .7)
    elif p.kind == "chest":
        paint(flat(((-1, -.12), (1, -.12), (1, tall), (-1, tall))), p.colour)
        paint(soft(((-1, -.10), (-.96, -.52), (-.55, -.84), (.55, -.84), (.96, -.52), (1, -.10))), p.colour)
        for u in (-.66, .66):
            paint(flat(((u - .10, -.78), (u + .10, -.78), (u + .10, tall), (u - .10, tall))), "#D9A73A", .2, .7)
        paint(flat(((-.18, -.24), (.18, -.24), (.18, .16), (-.18, .16))), "#F0C75A", .2, .8)
        cv.drawCircle(*rot(0, -.05), r * .06, fill("#4A2E1A"))
    elif p.kind == "barrel":
        paint(soft(((-.74, -tall), (0, -tall * 1.04), (.74, -tall), (.98, 0), (.74, tall), (0, tall * 1.04), (-.74, tall), (-.98, 0))), p.colour)
        for v in (-.62, .62):
            cv.drawPath(blob([rot(-.90, v * tall), rot(0, v * tall + .08), rot(.90, v * tall)], False), pen("#5B6070", .13))
        for u in (-.34, .34):
            cv.drawPath(blob([rot(u * .86, -tall * .98), rot(u * 1.12, 0), rot(u * .86, tall * .98)], False), ink(ik.line(p.colour), w * .7, .6))
    elif p.kind == "log":
        log(cv, pg, pr["pos"][i], p.size, float(pr["axis"][i]), float(pr["roll"][i]), p.colour, ik, w)
    elif p.kind == "rock":
        paint(soft(ROCK), p.colour)
        cv.drawPath(blob([rot(-.40, -.80), rot(-.10, -.30), rot(.42, -.18), rot(.98, .08)], False), ink(ik.line(p.colour), w * .8, .7))
        cv.drawPath(blob([rot(-.10, -.30), rot(-.22, .30)], False), ink(ik.line(p.colour), w * .7, .55))
    elif p.kind == "egg":
        paint(soft(EGG), p.colour)
        for u, v, q in ((-.30, -.10, .13), (.24, -.42, .10), (.30, .30, .15), (-.18, .52, .10)):
            cv.drawCircle(*rot(u, v), r * q, fill(mix(ik.c(p.colour), "#7A5A8A", .35)))
        glint(cv, x - r * .28, y - r * .42, r)
    elif p.kind == "scroll":
        paint(flat(((-1, -.22), (1, -.22), (1, .22), (-1, .22))), p.colour, .3)
        for u in (-1.08, 1.08):
            paint(soft([(u + .10 * a0, .24 * b0) for a0, b0 in CIRCLE]), "#8A5A34", .2, .8)
        paint(flat(((-.10, -.25), (.10, -.25), (.10, .25), (-.10, .25))), "#C8433A", .2, .7)
    elif p.kind == "stick":
        paint(soft(((-1, -.06), (-.4, -.15), (.3, -.10), (.55, -.38), (.62, -.32), (.46, -.06), (1.0, -.06), (.4, .12), (-.4, .10), (-1, .08))), p.colour, .15)
    elif p.kind == "gem":
        paint(flat(((-.90, -.25), (-.50, -.75), (.50, -.75), (.90, -.25), (0, 1))), p.colour)
        for a0, b0 in (((-.90, -.25), (.90, -.25)), ((-.38, -.25), (0, 1)), ((.38, -.25), (0, 1)), ((-.38, -.25), (-.12, -.75)), ((.38, -.25), (.12, -.75))):
            cv.drawLine(*rot(*a0), *rot(*b0), ink(mix(ik.c(p.colour), "#FFFFFF", .55), w * .8))
        glint(cv, x - r * .45, y - r * .48, r)
    else:                                               # lantern
        paint(soft(((-.6, .8), (-.75, -.3), (0, -.8), (.75, -.3), (.6, .8))), p.colour)
        for v in (-.78, .84):
            paint(flat(((-.55, v - .12), (.55, v - .12), (.55, v + .12), (-.55, v + .12))), "#3C4257", .2, .8)
    if gone > 0:
        erase = skia.Paint(AntiAlias=True, BlendMode=skia.BlendMode.kClear)
        for q in range(int(round(gone * 3))):
            for u, v in ((.95 - .62 * q, -.55), (1.05 - .62 * q, -.05), (.95 - .62 * q, .45), (.75 - .62 * q, .95), (.75 - .62 * q, -1.05)):
                cv.drawCircle(x + u * r, y + v * r, r * .42, erase)
        cv.restore()


def _poly(pts):
    p = skia.Path()
    p.addPoly([skia.Point(float(a), float(b)) for a, b in pts], True)
    return p


def glow(cv, pg, p, at, gone: float) -> None:
    """The light around a lantern or a gem. It is painted behind everybody, so it never washes over the hands and faces that hold it."""
    size, c, a = {"lantern": (3.4, "#FFE08A", .80), "gem": (2.6, p.colour, .5)}.get(p.kind, (0, "", 0))
    if size and gone < 1:
        x, y, k, z = pg.at(*at)
        if z > 0:
            R = p.size * k * size
            cv.drawCircle(x, y, R, skia.Paint(Shader=skia.GradientShader.MakeRadial(skia.Point(x, y), R, [col(c, a), col(c, a * .45), col(c, 0)], [0, .45, 1])))


def glint(cv, x, y, r):
    cv.drawOval(skia.Rect.MakeXYWH(x - r * .20, y - r * .12, r * .40, r * .22), fill("#FFFFFF", .6))


def log(cv, pg, at, r, axis, roll, colour, ik, w) -> None:
    """A real cylinder, seen as the camera sees it: both ends are projected, the bark spans them, and the near end is an ellipse.
    It lies across the way it rolls, turned a little so that its length shows."""
    q = axis + LOG_TURN
    lie, up = np.array([-math.sin(q), math.cos(q), 0]), np.array([0, 0, 1.0])
    out = np.array([math.cos(q), math.sin(q), 0])
    f = np.linspace(0, 2 * math.pi, 24, endpoint=False)
    ring = lambda s, k: np.array([pg.at(*(at + lie * s * LOG * r + (out * math.cos(v) + up * math.sin(v)) * r * k))[:2] for v in f])
    ends = {s: ring(s, 1.0) for s in (1, -1)}
    depth = {s: pg.at(*(at + lie * s * LOG * r))[3] for s in ends}
    near = min(depth, key=depth.get)
    cloud = np.concatenate([ends[1], ends[-1]]).astype(np.float32)
    form(cv, _poly(cv2.convexHull(cloud)[:, 0]), colour, ik, w, r * pg.at(*at)[2])
    for v in np.arange(6) * math.pi / 3 - roll:                    # grooves in the bark, on the side that is seen, turn with it
        p0, p1 = (at + lie * s * LOG * r * .96 + (out * math.cos(v) + up * math.sin(v)) * r for s in (near, -near * .55))
        n = out * math.cos(v) + up * math.sin(v)
        eye = pg.cam.eye[pg.i] - at
        if float(n @ eye) / np.linalg.norm(eye) > .12:
            cv.drawLine(*pg.at(*p0)[:2], *pg.at(*p1)[:2], ink(ik.line(colour), w * .8, .6))
    for k, c in ((1.0, "#E3C08E"), (.64, "#C79A62"), (.30, "#E3C08E")):
        form(cv, blob(ring(near, k * .97)), c, ik, w * .7, r * pg.at(*at)[2] * .3)
    c0 = at + lie * near * LOG * r
    for v in (-roll, 2.2 - roll):                                  # a crack in the wood, so that the turning can be seen
        cv.drawLine(*pg.at(*(c0 + (out * math.cos(v) + up * math.sin(v)) * r * .25))[:2], *pg.at(*(c0 + (out * math.cos(v) + up * math.sin(v)) * r * .85))[:2], ink(ik.line("#C79A62"), w * .8, .8))
