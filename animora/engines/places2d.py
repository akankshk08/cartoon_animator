"""Painted set pieces for the cave, the ruins, the snowfield and the school yard."""
from __future__ import annotations
import math
import numpy as np
import skia
from .draw2d import blob, col, fill, ink, mix

KINDS = ("cavewall", "stalagmite", "stalactite", "crystal", "arch", "column", "brokenwall", "block", "peak", "pine", "drift", "schoolhouse", "flagpole", "bench")


def poly(pts):
    p = skia.Path()
    p.addPoly([skia.Point(float(a), float(b)) for a, b in pts], True)
    return p


def piece(cv, pg, q, shape, c, ln, w, rng, t, sway):
    kind = q["kind"]
    x, y, k, _ = pg.at(q["x"], q["y"], q.get("z", 0.0))
    s, W = q["s"] * k, pg.W
    at = lambda a, z, y0=None: pg.at(q["x"] + a, q["y"] if y0 is None else y0, z)[:2]
    if kind == "cavewall":
        for depth, colour, top, seed in ((q["y"], "#4A4460", 5.2, 1), (q["y"] - 1.6, "#3A3550", 6.4, 2)):
            r = np.random.default_rng(seed)
            xs = np.linspace(-26, 26, 34)
            up = [pg.at(a, depth, top + 1.1 * math.sin(a * .55 + seed) + r.uniform(-.5, .5))[:2] for a in xs]
            back = depth == q["y"]
            if back:                                                    # far wall, lit by an opening on the left
                cv.drawRect(skia.Rect.MakeLTRB(0, 0, W, y + 2), fill(c("#57506F")))
                hx, hy, hk, _ = pg.at(-3.4, depth + 4, 3.4)
                mouth = blob([(hx + math.cos(a) * hk * (2.1 + .22 * math.sin(3 * a)), hy - math.sin(a) * hk * (1.7 + .2 * math.cos(4 * a))) for a in np.linspace(0, 2 * math.pi, 14, endpoint=False)])
                cv.drawCircle(hx, hy, hk * 6.5, skia.Paint(Shader=skia.GradientShader.MakeRadial(skia.Point(hx, hy), hk * 6.5, [col("#CFE6F2", .60), col("#8FA8D0", .20), col("#8FA8D0", 0)], [0, .45, 1])))
                cv.drawPath(mouth, fill("#DDF0F6"))
                cv.drawPath(mouth, ink("#8C96BE", w * 2))
            hang = skia.Path()
            hang.moveTo(-10, -10)
            for a in up:
                hang.lineTo(*map(float, a))
            hang.lineTo(W + 10, -10)
            hang.close()
            cv.drawPath(hang, fill(c(colour)))
            cv.drawPath(hang, ink(ln(colour), w))
        beam = pg.at(-3.4, 9, 4.2)[:2]
        ray = poly([(beam[0] - k * .7, beam[1]), (beam[0] + k * .7, beam[1]), pg.at(2.6, 1.0, 0)[:2], pg.at(-1.6, 1.0, 0)[:2]])
        cv.drawPath(ray, fill("#DDF0FF", .10))
    elif kind in ("stalagmite", "stalactite"):
        up = -1 if kind == "stalagmite" else 1
        b = s * .17
        shape(blob([(x - b * 1.2, y), (x - b * .55, y + up * s * .45), (x - b * .12, y + up * s * .92), (x, y + up * s), (x + b * .14, y + up * s * .90), (x + b * .60, y + up * s * .42), (x + b * 1.2, y)]), "#6E6685", sh=.02)
        for u in (.25, .5):
            cv.drawLine(x - b * (.9 - u), y + up * s * u, x + b * (.3 - u * .4), y + up * s * (u + .02), ink(ln("#6E6685"), w * .8, .5))
    elif kind == "crystal":
        h = ("#6FD8E8", "#B48CF2", "#7DE0B0")[q["seed"] % 3]
        glow = .35 + .10 * math.sin(t * 1.4 + q["seed"] % 9)
        cv.drawCircle(x, y - s * .4, s * 1.6, skia.Paint(Shader=skia.GradientShader.MakeRadial(skia.Point(x, y - s * .4), s * 1.6, [col(h, glow), col(h, 0)])))
        for a, L in ((-.55, .70), (.50, .78), (0, 1.0)):
            tip = (x + math.sin(a) * s * L, y - math.cos(a) * s * L)
            n = (math.cos(a) * s * .13, math.sin(a) * s * .13)
            m = (x + (tip[0] - x) * .74, y + (tip[1] - y) * .74)
            shape(poly([(x - n[0] * .8, y - n[1] * .8), (m[0] - n[0], m[1] - n[1]), tip, (m[0] + n[0], m[1] + n[1]), (x + n[0] * .8, y + n[1] * .8)]), h)
            cv.drawLine(x, y, *m, ink(mix(c(h), "#FFFFFF", .55), w))
    elif kind == "column":
        b = s * .11 if s / k > 2.5 else k * .36
        shape(poly([(x - b * 1.45, y), (x - b * 1.45, y - k * .22), (x + b * 1.45, y - k * .22), (x + b * 1.45, y)]), "#D8CDB2", sh=.01)
        r = np.random.default_rng(q["seed"])
        top = [(x + b * u, y - s - k * r.uniform(-.12, .16)) for u in (-1, -.4, .1, .6, 1)]
        shape(poly([(x - b, y - k * .22), *top, (x + b, y - k * .22)]), "#E4DAC0", sh=.02)
        for u in (-.45, 0, .45):
            cv.drawLine(x + b * u, y - k * .3, x + b * u, y - s * .94, ink(ln("#D8CDB2"), w * .8, .45))
        for z in (.36, .70):
            cv.drawLine(x - b, y - s * z, x + b, y - s * (z + .01), ink(ln("#D8CDB2"), w * .8, .6))
        cv.drawPath(blob([(x - b, y - k * .2), (x - b * .9, y - s * .30), (x - b * .4, y - s * .18), (x - b * .2, y - k * .2)]), fill(c("#7FA05A"), .85))
    elif kind == "arch":
        a = np.linspace(0, math.pi, 13)
        out = [at(-2.0, 0), at(-2.0, 2.6), *[at(-math.cos(v) * 2.0, 2.6 + math.sin(v) * 2.1) for v in a], at(2.0, 2.6), at(2.0, 0)]
        inn = [at(1.25, 0), *[at(math.cos(v) * 1.25, 2.6 + math.sin(v) * 1.3) for v in a], at(-1.25, 0)]
        shape(poly([*out, *inn]), "#D6CAAC", sh=.01)
        for v in np.linspace(.15, math.pi - .15, 7):
            cv.drawLine(*at(math.cos(v) * 1.25, 2.6 + math.sin(v) * 1.3), *at(math.cos(v) * 2.0, 2.6 + math.sin(v) * 2.1), ink(ln("#D6CAAC"), w, .7))
        for z in (.8, 1.7, 2.6):
            for u in (-2.0, 1.25):
                cv.drawLine(*at(u, z), *at(u + .75, z), ink(ln("#D6CAAC"), w, .7))
        for u in (-1.9, -1.6, 1.5, 1.85):                              # ivy
            g = at(u, 3.0 + .6 * abs(math.sin(u * 5)))
            cv.drawPath(blob([(g[0] - k * .16, g[1]), (g[0] + sway * k * 2, g[1] + k * (1.1 + .4 * math.sin(u * 9))), (g[0] + k * .16, g[1])]), fill(c("#6E9A4C"), .95))
    elif kind == "brokenwall":
        r = np.random.default_rng(q["seed"])
        n = q["n"]
        top = []
        for j in range(n):
            z = q["s"] * r.uniform(.45, 1.0)
            top += [at(j * .9 - n * .45, z), at((j + 1) * .9 - n * .45, z)]
        shape(poly([at(-n * .45, 0), *top, at(n * .45, 0)]), "#CFC3A6", sh=.01)
        for z in np.arange(.45, q["s"] * .5, .45):
            cv.drawLine(*at(-n * .45, z), *at(n * .45, z), ink(ln("#CFC3A6"), w * .8, .5))
    elif kind == "block":
        shape(poly([(x - s, y), (x - s * .94, y - s * .9), (x + s * .85, y - s), (x + s, y)]), "#D8CDB2", sh=.10)
    elif kind == "peak":
        pts = [(x - s * 1.5, y), (x - s * .62, y - s * .62), (x - s * .40, y - s * .55), (x, y - s), (x + s * .36, y - s * .60), (x + s * .60, y - s * .68), (x + s * 1.5, y)]
        cv.drawPath(poly(pts), fill(c("#8FA6CC")))
        cv.drawPath(poly([(x, y - s), (x + s * .36, y - s * .60), (x + s * .60, y - s * .68), (x + s * 1.5, y), (x + s * .3, y), (x + s * .1, y - s * .5)]), fill(c("#7A90BA")))
        cv.drawPath(poly([(x - s * .24, y - s * .76), (x, y - s), (x + s * .22, y - s * .76), (x + s * .10, y - s * .70), (x, y - s * .78), (x - s * .12, y - s * .68)]), fill(c("#FFFFFF")))
    elif kind == "pine":
        shape(poly([(x - s * .035, y), (x - s * .03, y - s * .25), (x + s * .03, y - s * .25), (x + s * .035, y)]), "#6B4A36")
        X = x + sway * s * .6
        for j, (z, b) in enumerate(((.14, .30), (.36, .24), (.58, .17))):
            top = (X, y - s * (z + .42))
            shape(blob([(X - s * b, y - s * z), (X - s * b * .45, y - s * (z + .16)), top, (X + s * b * .45, y - s * (z + .16)), (X + s * b, y - s * z), (X + s * b * .4, y - s * (z - .03)), (X - s * b * .4, y - s * (z - .03))]), ("#3F7A66", "#478A70", "#52987A")[j], sh=.02)
            cv.drawPath(blob([(X - s * b * .62, y - s * (z + .10)), top, (X + s * b * .62, y - s * (z + .10)), (X + s * b * .2, y - s * (z + .15)), (X - s * b * .2, y - s * (z + .13))]), fill(c("#FFFFFF"), .95))
    elif kind == "drift":
        cv.drawPath(blob([(x - s * 1.6, y + s * .05), (x - s * .7, y - s * .26), (x + s * .3, y - s * .34), (x + s * 1.6, y + s * .05)]), fill(c("#FFFFFF")))
        cv.drawPath(blob([(x - s * .4, y + s * .04), (x + s * .5, y - s * .24), (x + s * 1.6, y + s * .05)]), fill(c("#CFDDEF"), .8))
    elif kind == "schoolhouse":
        box = lambda x0, x1, z0, z1: poly([at(x0, z0), at(x0, z1), at(x1, z1), at(x1, z0)])
        shape(box(-5.6, 5.6, 0, 3.4), "#E9B872", sh=.005)
        shape(box(-1.5, 1.5, 0, 4.6), "#F0C98A", sh=.005)
        shape(poly([at(-1.9, 4.6), at(0, 6.0), at(1.9, 4.6)]), "#B5523F")
        shape(box(-6.0, -1.5, 3.4, 3.8), "#B5523F")
        shape(box(1.5, 6.0, 3.4, 3.8), "#B5523F")
        shape(box(-.65, .65, 0, 1.9), "#6E4A8A")
        cx, cy = at(0, 3.5)
        cv.drawCircle(cx, cy, k * .48, fill(c("#FFFDF2")))
        cv.drawCircle(cx, cy, k * .48, ink(ln("#B5523F"), w * 1.5))
        cv.drawLine(cx, cy, cx, cy - k * .34, ink(ln("#3A3040"), w * 1.4))
        cv.drawLine(cx, cy, cx + k * .22, cy + k * .08, ink(ln("#3A3040"), w * 1.4))
        for u in (-4.8, -3.6, -2.4, 2.4, 3.6, 4.8):
            pane = box(u - .38, u + .38, 1.1, 2.5)
            shape(pane, "#9CC8DC")
            cv.drawLine(*at(u, 1.1), *at(u, 2.5), ink(c("#FFF6E6"), w * 2))
            cv.drawLine(*at(u - .38, 1.8), *at(u + .38, 1.8), ink(c("#FFF6E6"), w * 2))
    elif kind == "flagpole":
        cv.drawLine(x, y, x, y - s, ink(c("#8A92A6"), max(2, k * .07)))
        f = [(x, y - s)] + [(x + k * u, y - s + k * (.10 * math.sin(t * 4 + u * 4) * u)) for u in (.5, 1.0, 1.4)]
        shape(poly([*f, *[(a, b + k * .8) for a, b in f[::-1]]]), "#E8744A")
    elif kind == "bench":
        for u in (-.75, .75):
            cv.drawLine(*at(u, 0), *at(u, .45), ink(c("#5B4636"), max(2, k * .08)))
        shape(poly([at(-1, .42), at(-1, .54), at(1, .54), at(1, .42)]), "#B07A4A")
        shape(poly([at(-1, .72), at(-1, .98), at(1, .98), at(1, .72)]), "#B07A4A")
