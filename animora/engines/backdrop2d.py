"""Painted 2D environments. Everything is placed in the 3D world, so parallax comes from the real camera."""
from __future__ import annotations
import math
import numpy as np
import skia
from .draw2d import Ink, blob, col, fill, ink, mix, mix_hex
from .places2d import KINDS as PLACES, piece as place_piece
from .sets import GROUND, TIMES


def grad(p0, p1, colours, stops=None):
    return skia.GradientShader.MakeLinear([skia.Point(*map(float, p0)), skia.Point(*map(float, p1))], [col(c) for c in colours], stops)


class Page:
    """World-to-pixel helper for one frame."""

    def __init__(self, cam, i, W, H):
        self.cam, self.i, self.W, self.H = cam, i, W, H
        self.f = .5 / math.tan(math.radians(cam.fov[i]) / 2) * H
        r, u, f = cam.basis(i)
        self.horizon = H / 2 + f[2] / max(.05, math.hypot(f[0], f[1])) * self.f

    def at(self, x, y, z):
        q, d = self.cam.project(np.array([[x, y, z]]), self.i)
        return q[0, 0] * self.H + self.W / 2, q[0, 1] * self.H + self.H / 2, self.f / max(.05, d[0]), d[0]


def sky(cv, pg: Page, time: str, t: float):
    top, bot, near, far, sun, shade, _ = TIMES[time]
    W, H, hz = pg.W, pg.H, pg.horizon
    p = skia.Paint(Shader=grad((0, hz - H * 1.05), (0, hz), [top, mix(top, bot, .55), bot], [0, .55, 1]))
    cv.drawRect(skia.Rect.MakeWH(W, H), p)
    sx, sy = W * (.76 if time != "sunset" else .66), hz - H * (.62 if time in ("day", "night") else .34 if time == "morning" else .13)
    glow = skia.GradientShader.MakeRadial(skia.Point(sx, sy), H * .62, [col(sun, .85), col(sun, .25), col(sun, 0)], [0, .28, 1])
    cv.drawRect(skia.Rect.MakeWH(W, H), skia.Paint(Shader=glow))
    cv.drawCircle(sx, sy, H * .055, fill(mix(sun, "#FFFFFF", .55)))
    if time == "night":
        rng = np.random.default_rng(4)
        for k in range(90):
            x, y = rng.uniform(0, W), rng.uniform(0, max(1, hz * .9))
            cv.drawCircle(x, y, rng.uniform(.6, 1.7) * H / 720, fill("#FFFFFF", .35 + .5 * abs(math.sin(t * 1.3 + k))))
    else:
        for r in range(3):                                     # soft painted light bands
            a = math.pi * (.62 + r * .13)
            q = skia.Path()
            for da, L in ((-.035, 0), (-.05, 1.9), (.05, 1.9), (.035, 0)):
                pt = (sx + math.cos(a + da) * H * L, sy + math.sin(a + da) * H * L)
                q.moveTo(*pt) if q.isEmpty() else q.lineTo(*pt)
            cv.drawPath(q, fill(sun, .06))


def ground(cv, pg: Page, scene, time):
    top, bot, near, far, sun, shade, _ = TIMES[time]
    g = GROUND[scene.location]
    if g:
        k = {"morning": .06, "day": 0, "sunset": .28, "night": .62}[time]
        near, far = mix(g[0], shade if time == "night" else sun, k), mix(g[1], shade if time == "night" else sun, k)
    hz = pg.horizon
    cv.drawRect(skia.Rect.MakeLTRB(0, hz, pg.W, pg.H), skia.Paint(Shader=grad((0, hz), (0, pg.H), [mix(far, bot, .35), far, near], [0, .25, 1])))
    if scene.location == "room":
        for x in np.arange(-12, 12, .55):
            a, b = pg.at(x, 4.2, 0), pg.at(x, -1.4, 0)
            cv.drawLine(a[0], a[1], b[0], b[1], ink(mix(near, "#3A2010", .35), max(1, pg.H / 700), .5))
    elif scene.location not in ("street", "school"):
        rng = np.random.default_rng(9)
        for _ in range(26):                                    # broad brush patches break up the flat green
            x, y, s = rng.uniform(-14, 14), rng.uniform(-1, 20), rng.uniform(.8, 2.4)
            px, py, k, d = pg.at(x, y, 0)
            if d > .5:
                cv.drawOval(skia.Rect.MakeXYWH(px - s * k, py - s * k * .10, 2 * s * k, s * k * .20), fill(mix(near, sun if rng.random() < .5 else shade, .22), .35))


WIDE = ("hill", "peak", "sea", "water", "wall", "pavement", "cavewall", "schoolhouse", "brokenwall")


def piece(cv, pg: Page, q: dict, ik: Ink, scene, time: str, t: float, wind: float):
    kind, rng = q["kind"], np.random.default_rng(q["seed"])
    x, y, k, d = pg.at(q["x"], q["y"], q.get("z", 0.0))
    if d < .4:
        return
    s = q["s"] * k
    W, H = pg.W, pg.H
    if x + s * 2.2 < 0 and kind not in WIDE or x - s * 2.2 > W and kind not in WIDE:
        return
    top, bot, near, far, sun, shade, light = TIMES[time]
    haze = min(.72, max(0, (d - 7) / 75))
    c = lambda h: mix(ik.c(h), bot, haze)
    dk = lambda h: mix(ik.dark(h), bot, haze)
    ln = lambda h: mix(ik.line(h), bot, min(.9, haze * 1.6))
    w = max(.8, H * .0032 * min(1, 7 / d))
    sway = math.sin(t * (1.1 + wind) + q["seed"] % 7) * (.012 + .035 * wind)

    def shape(path, h, stroke=True, sh=.0):
        cv.drawPath(path, fill(c(h)))
        if sh:
            cv.save()
            cv.clipPath(path, skia.ClipOp.kIntersect, True)
            m = skia.Path(path)
            m.offset(-s * sh, -s * sh * .8)
            o = skia.Path()
            o.addRect(path.getBounds().makeOutset(s, s))
            o.addPath(m)
            o.setFillType(skia.PathFillType.kEvenOdd)
            cv.drawPath(o, fill(dk(h)))
            cv.restore()
        if stroke:
            cv.drawPath(path, ink(ln(h), w))

    def leafy(cx, cy, r, h, lobes=11):
        a = np.linspace(0, 2 * math.pi, lobes, endpoint=False)
        rr = r * (1 + rng.uniform(-.10, .14, lobes))
        p = skia.Path()
        pts = np.c_[cx + np.cos(a) * rr, cy + np.sin(a) * rr * .86]
        p.moveTo(*map(float, pts[0]))
        for j in range(lobes):                                # scalloped foliage edge
            b0, b1 = pts[j], pts[(j + 1) % lobes]
            m = (b0 + b1) / 2 + ((b0 + b1) / 2 - (cx, cy)) * .30
            p.quadTo(*map(float, (*m, *b1)))
        p.close()
        shape(p, h, sh=.05 if kind == "bush" else .035)

    if kind in PLACES:
        place_piece(cv, pg, q, shape, c, ln, w, rng, t, sway)
    elif kind == "cloud":
        p = skia.Path()
        dx = t * .004 * H * (1 + wind)
        for j in range(5):
            r = s * (.16 + .13 * math.sin(math.pi * (j + .6) / 5))
            p.addOval(skia.Rect.MakeXYWH(x + dx + (j - 2.4) * s * .20 - r, y - r * 1.1, 2 * r, 1.7 * r))
        cv.drawPath(p, fill(mix("#FFFFFF", sun if time != "night" else shade, .25 if time != "sunset" else .55), .82))
    elif kind == "hill":
        p = blob([(x - s * 2.6, y + s * .3), (x - s * 1.4, y - s * .45), (x, y - s), (x + s * 1.5, y - s * .40), (x + s * 2.6, y + s * .3)])
        green = scene.location != "snowfield"
        cv.drawPath(p, skia.Paint(AntiAlias=True, Shader=grad((0, y - s), (0, y), [c(mix_hex(far_hex(far), "#5E9A5A", .5) if green else "#D5E3F2"), c(far_hex(far) if green else "#EEF5FC")])))
    elif kind == "tree":
        tr = blob([(x - s * .055, y), (x - s * .035, y - s * .30), (x - s * .05, y - s * .55), (x + s * .05, y - s * .55), (x + s * .035, y - s * .30), (x + s * .065, y)])
        shape(tr, "#8A5A3C", sh=.03)
        g = ("#5DAA4B", "#6DB850", "#4C9A55") if time != "sunset" else ("#8C9A45", "#B08A42", "#6F8A4A")
        X = x + sway * s
        for ox, oy, r, j in ((-.17, -.60, .19, 2), (.18, -.62, .18, 0), (0, -.80, .23, 1)):
            leafy(X + ox * s, y + oy * s, r * s, g[(j + q["seed"]) % 3], 12)
    elif kind == "palm":
        shape(blob([(x - s * .04, y), (x + s * .05, y - s * .5), (x + s * .12, y - s * .86), (x + s * .17, y - s * .84), (x + s * .11, y - s * .5), (x + s * .05, y)]), "#A9764A", sh=.02)
        for a in np.linspace(-.3, math.pi + .3, 7):
            tip = np.array([x + s * .145 + math.cos(a) * s * .42, y - s * .86 - math.sin(a) * s * .20 + s * .10 + sway * s])
            shape(blob([(x + s * .145, y - s * .87), ((x + s * .145 + tip[0]) / 2, (y - s * .87 + tip[1]) / 2 - s * .10), tip, ((x + s * .145 + tip[0]) / 2, (y - s * .87 + tip[1]) / 2 - s * .02)]), "#4FA35A")
    elif kind == "bush":
        leafy(x, y - s * .34, s * .55, "#5FAE52" if time != "sunset" else "#8A9448", 10)
    elif kind == "rock":
        shape(blob([(x - s, y), (x - s * .8, y - s * .7), (x - s * .1, y - s), (x + s * .75, y - s * .65), (x + s, y)]), "#9AA0AE", sh=.16)
    elif kind == "tuft":
        for j in (-1, 0, 1):
            tip = (x + j * s * .55 + sway * s * 5, y - s * (1.1 - .25 * abs(j)))
            cv.drawPath(blob([(x + j * s * .15 - s * .09, y), tip, (x + j * s * .15 + s * .09, y)], False), fill(c(mix_hex(far_hex(near), "#3E8A3C", .45))))
    elif kind == "flower":
        cx, cy = x + sway * s * 4, y - s * 1.1
        cv.drawLine(x, y, cx, cy, ink(c("#4C9440"), max(1, s * .10)))
        h = ("#FFFFFF", "#FFD94F", "#FF8FA8", "#B99CF2")[q["seed"] % 4]
        for a in range(5):
            cv.drawCircle(cx + math.cos(a * 1.257) * s * .20, cy + math.sin(a * 1.257) * s * .18, s * .16, fill(c(h)))
        cv.drawCircle(cx, cy, s * .12, fill(c("#F2A93B")))
    elif kind == "reed":
        for j in (-1, 0, 1):
            tip = (x + (j * .16 + sway * 3) * s, y - s * (1 - .14 * abs(j)))
            cv.drawLine(x + j * s * .05, y, tip[0], tip[1], ink(c("#6F8F3F"), max(1, s * .045)))
            if j == 0:
                cv.drawLine(tip[0], tip[1], tip[0], tip[1] - s * .16, ink(c("#7A4A2C"), max(2, s * .09)))
    elif kind == "mushroom":
        shape(blob([(x - s * .25, y), (x - s * .2, y - s * .6), (x + s * .2, y - s * .6), (x + s * .25, y)]), "#F4E6CF")
        shape(blob([(x - s * .8, y - s * .5), (x - s * .5, y - s * 1.1), (x, y - s * 1.3), (x + s * .5, y - s * 1.1), (x + s * .8, y - s * .5)]), "#D8503F", sh=.12)
    elif kind == "fence":
        for j in range(q["n"]):
            fx, fy, fk, _ = pg.at(q["x"] + j * .75, q["y"], 0)
            u = fk
            if j < q["n"] - 1:
                nx, ny, _, _ = pg.at(q["x"] + (j + 1) * .75, q["y"], 0)
                for hh in (.35, .68):
                    cv.drawLine(fx, fy - hh * u, nx, ny - hh * u, ink(ln("#D9B78C"), u * .11 + 2 * w))
                    cv.drawLine(fx, fy - hh * u, nx, ny - hh * u, ink(c("#D9B78C"), u * .11))
        for j in range(q["n"]):
            fx, fy, fk, _ = pg.at(q["x"] + j * .75, q["y"], 0)
            shape(blob([(fx - fk * .07, fy), (fx - fk * .065, fy - fk * .9), (fx, fy - fk * .98), (fx + fk * .065, fy - fk * .9), (fx + fk * .07, fy)]), "#E7C79C", sh=.04)
    elif kind in ("water", "sea"):
        if kind == "sea":
            a0, a1 = pg.at(0, 60, 0)[1], pg.at(0, 7.5, 0)[1]
            r = skia.Rect.MakeLTRB(0, a0, W, a1)
        else:
            y1, y0 = pg.at(q["x"], q["y"] - 2.3, 0)[1], pg.at(q["x"], q["y"] + 4.5, 0)[1]
            r = skia.Rect.MakeLTRB(x - s * 1.25, y0, x + s * 1.25, y1)
        p = skia.Path()
        p.addRect(r) if kind == "sea" else p.addOval(r)
        cv.drawPath(p, skia.Paint(AntiAlias=True, Shader=grad((0, r.top()), (0, r.bottom()), [mix(bot, "#6FC3D8", .35), mix("#3E8FB5", top, .45)])))
        cv.save()
        cv.clipPath(p, skia.ClipOp.kIntersect, True)
        for j in range(26):
            u = rng.random()
            yy = r.top() + r.height() * u
            xx = r.left() + r.width() * ((rng.random() + t * .012 * (1 if j % 2 else -1)) % 1)
            L = r.width() * (.02 + .06 * u) * (1 + .4 * math.sin(t * 1.6 + j))
            cv.drawLine(xx - L, yy, xx + L, yy, ink(mix(sun, "#FFFFFF", .4), max(1, H * .003 * (.4 + u)), .55))
        cv.restore()
        if kind == "water":
            cv.drawPath(p, ink(mix(near, "#7A5A36", .4), max(1.5, H * .006)))
    elif kind == "house":
        h, b = s, s * .46
        cc = ("#E8A87C", "#C38D9E", "#85B8A5", "#E8C07D", "#8FA8D0")[q["seed"] % 5]
        r = skia.Path()
        r.addRect(skia.Rect.MakeLTRB(x - b, y - h, x + b, y))
        shape(r, cc, sh=.02)
        shape(blob([(x - b * 1.12, y - h), (x - b * 1.05, y - h * 1.05), (x, y - h * 1.24), (x + b * 1.05, y - h * 1.05), (x + b * 1.12, y - h)]), "#A5524A", sh=.02)
        for r0 in range(3):
            for c0 in (-1, 0, 1):
                q0 = skia.Rect.MakeXYWH(x + c0 * b * .6 - b * .17, y - h * (.92 - r0 * .27), b * .34, h * .16)
                lit = time in ("night", "sunset") and (q["seed"] >> (r0 * 3 + c0 + 1)) % 3
                cv.drawRect(q0, fill("#FFD98A" if lit else c("#4C5F86")))
                cv.drawRect(q0, ink(c("#FFF4E0"), w * 1.6))
    elif kind in ("lamp", "lampstand"):
        cv.drawLine(x, y, x, y - s, ink(c("#3C4257"), max(2, s * .035)))
        if time in ("night", "sunset") or kind == "lampstand":
            cv.drawCircle(x, y - s, s * .5, skia.Paint(Shader=skia.GradientShader.MakeRadial(skia.Point(x, y - s), s * .5, [col("#FFE3A0", .7), col("#FFE3A0", 0)])))
        shape(blob([(x - s * .10, y - s * .93), (x - s * .06, y - s * 1.07), (x + s * .06, y - s * 1.07), (x + s * .10, y - s * .93)]), "#FFE7B0")
    elif kind == "pavement":
        a0, a1 = pg.at(0, 4.6, 0)[1], pg.at(0, 2.6, 0)[1]
        cv.drawRect(skia.Rect.MakeLTRB(0, a0, W, a1), fill(c("#C9C6C0")))
        cv.drawLine(0, a1, W, a1, ink(c("#8E8B88"), max(2, H * .008)))
    elif kind == "wall":
        cv.drawRect(skia.Rect.MakeLTRB(0, 0, W, y), fill(ik.c("#F0D9B5")))
        for j in range(-14, 15):
            xx = pg.at(j * .8, 4.2, 0)[0]
            cv.drawRect(skia.Rect.MakeLTRB(xx - k * .09, 0, xx + k * .09, y), fill(ik.c("#E9CDA2")))
        cv.drawRect(skia.Rect.MakeLTRB(0, y - k * .20, W, y), fill(ik.c("#FFF6E6")))
        cv.drawLine(0, y - k * .20, W, y - k * .20, ink(ik.c("#C9A77A"), w))
    elif kind == "window":
        b = k * .85
        cy = y - k * 1.65
        r = skia.Rect.MakeLTRB(x - b, cy - b * .85, x + b, cy + b * .85)
        cv.drawRect(r, skia.Paint(Shader=grad((0, r.top()), (0, r.bottom()), [top, bot])))
        for a, z in (((x, r.top()), (x, r.bottom())), ((r.left(), cy), (r.right(), cy))):
            cv.drawLine(*a, *z, ink("#FFF9EC", k * .05))
        cv.drawRect(r, ink("#FFF9EC", k * .12))
        cv.drawRect(r.makeOutset(k * .06, k * .06), ink(ik.line("#C9A77A"), w))
        for sd in (-1, 1):
            shape(blob([(x + sd * b * 1.35, r.top() - k * .12), (x + sd * b * .65, r.top() - k * .12), (x + sd * b * .92, cy), (x + sd * b * .82, r.bottom() + k * .18), (x + sd * b * 1.35, r.bottom() + k * .18)]), "#D96C5F", sh=.02)
    elif kind == "shelf":
        r = skia.Path()
        r.addRect(skia.Rect.MakeLTRB(x - k * .7, y - s, x + k * .7, y))
        shape(r, "#A66E45", sh=.02)
        for row in range(3):
            yy = y - s * (.10 + row * .30)
            xx = x - k * .62
            while xx < x + k * .5:
                bw, bh = k * rng.uniform(.06, .13), s * rng.uniform(.16, .24)
                cv.drawRect(skia.Rect.MakeXYWH(xx, yy - bh, bw, bh), fill(ik.c(("#D85A4A", "#3F8FA8", "#E8B84A", "#6FA86A", "#8A6FB8")[rng.integers(5)])))
                xx += bw + k * .012
            cv.drawLine(x - k * .7, yy, x + k * .7, yy, ink(ik.line("#A66E45"), w * 1.6))
    elif kind == "sofa":
        for b0 in ([(-1.25, 0), (-1.25, .95), (-1.0, 1.05), (1.0, 1.05), (1.25, .95), (1.25, 0)], [(-1.05, .02), (-1.05, .48), (1.05, .48), (1.05, .02)]):
            shape(blob([(x + a * k, y - z * k) for a, z in b0]), "#4F8F97", sh=.03)
    elif kind == "rug":
        cv.drawOval(skia.Rect.MakeLTRB(x - s, y - s * .16, x + s, y + s * .16), fill(ik.c("#C9584F")))
        cv.drawOval(skia.Rect.MakeLTRB(x - s * .82, y - s * .13, x + s * .82, y + s * .13), ink(ik.c("#F2D9A8"), s * .03))


def far_hex(c) -> str:
    return c if isinstance(c, str) else "#%02X%02X%02X" % tuple(int(v * 255) for v in c)


def weather(cv, W, H, kind: str, t: float, wind: float):
    if kind in ("rain", "snow"):
        rng = np.random.default_rng(2)
        for j in range(170 if kind == "rain" else 120):
            z = rng.uniform(.4, 1)
            if kind == "rain":
                y = (rng.random() + t * 1.9 * z) % 1 * 1.1 - .05
                x = (rng.random() + y * .10) % 1
                cv.drawLine(x * W, y * H, x * W + H * .008 * z, y * H + H * .05 * z, ink("#DCEBFF", max(1, H * .0018 * z), .5))
            else:
                y = (rng.random() + t * .11 * z) % 1
                x = (rng.random() + .02 * math.sin(t + j)) % 1
                cv.drawCircle(x * W, y * H, H * .006 * z, fill("#FFFFFF", .85))
    elif kind == "windy":
        rng = np.random.default_rng(5)
        for j in range(16):                                    # drifting leaves
            z = rng.uniform(.5, 1)
            u = (rng.random() + t * .16 * z) % 1
            x, y = u * 1.2 - .1, rng.uniform(.1, .85) + .04 * math.sin(t * 2.4 * z + j)
            cv.save()
            cv.translate(x * W, y * H)
            cv.rotate(math.degrees(t * 2.6 * z + j))
            r = H * .008 * z
            cv.drawPath(blob([(-r * 1.6, 0), (0, -r * .7), (r * 1.6, 0), (0, r * .7)]), fill(("#D9853B", "#B5A642", "#8FAF4A")[j % 3], .9))
            cv.restore()
