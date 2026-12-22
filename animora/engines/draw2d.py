"""Vector drawing of characters: inked outlines, two-tone cel shading and turnable heads."""
from __future__ import annotations
import math
import numpy as np
import skia
from ..schemas import Character
from .face import FI
from .skeleton import J, Dims


def rgb(h: str):
    return tuple(int(h[i:i + 2], 16) / 255 for i in (1, 3, 5))


def col(c, a: float = 1.0) -> int:
    c = rgb(c) if isinstance(c, str) else c
    return skia.Color4f(*(min(1, max(0, v)) for v in c), a).toColor()


def mix(a, b, t: float):
    a, b = (rgb(v) if isinstance(v, str) else v for v in (a, b))
    return tuple(x + (y - x) * t for x, y in zip(a, b))


def fill(c, a=1.0) -> skia.Paint:
    return skia.Paint(AntiAlias=True, Color=col(c, a))


def ink(c, w, a=1.0) -> skia.Paint:
    return skia.Paint(AntiAlias=True, Color=col(c, a), Style=skia.Paint.kStroke_Style, StrokeWidth=w, StrokeCap=skia.Paint.kRound_Cap, StrokeJoin=skia.Paint.kRound_Join)


def blob(pts, closed=True) -> skia.Path:
    """Smooth Catmull-Rom path through points."""
    p, n = skia.Path(), len(pts)
    p.moveTo(*map(float, pts[0]))
    for i in range(n if closed else n - 1):
        a, b, c, d = (pts[(i + k) % n] if closed else pts[min(max(i + k, 0), n - 1)] for k in (-1, 0, 1, 2))
        c1, c2 = np.add(b, np.subtract(c, a) / 6), np.subtract(c, np.subtract(d, b) / 6)
        p.cubicTo(*map(float, (*c1, *c2, *c)))
    if closed:
        p.close()
    return p


class Ink:
    """Light direction, palette tint and line weight for one shot."""

    def __init__(self, shade, light_dir=(-.45, -.8), light="#FFFFFF", tint=0.0, look="cartoon"):
        self.shade, self.dir, self.light, self.tint, self.anime = shade, light_dir, light, tint, look.startswith("anime")

    def c(self, h):
        return mix(h, self.light, self.tint) if self.tint else rgb(h)

    def dark(self, h, k=.34):
        return mix(tuple(a * b for a, b in zip(self.c(h), (.80, .74, .84))), self.shade, k * .55)

    def line(self, h):
        return mix(tuple(v * .30 for v in self.c(h)), "#1A1026", .45)


def form(cv, path, base, ik: Ink, w, scale, shade=True, line=True):
    """Fill, core shadow, rim light and outline for one shape."""
    cv.drawPath(path, fill(ik.c(base)))
    if shade:
        cv.save()
        cv.clipPath(path, skia.ClipOp.kIntersect, True)
        b = path.getBounds()
        m = skia.Path(path)
        m.offset(ik.dir[0] * scale * .42, ik.dir[1] * scale * .30)
        out = skia.Path()
        out.addRect(b.makeOutset(scale * 2, scale * 2))
        out.addPath(m)
        out.setFillType(skia.PathFillType.kEvenOdd)
        cv.drawPath(out, fill(ik.dark(base)))
        cv.restore()
    if line:
        cv.drawPath(path, ink(ik.line(base), w))


def limb(cv, pts, r0, r1, base, ik, w):
    """Rubber-hose limb through three joints, tapering from r0 to r1."""
    p = np.asarray(pts, float)
    t = np.linspace(0, 1, 9)[:, None]
    mid = p[1] * 1.5 - (p[0] + p[2]) * .25                # curve passes close to the elbow or knee
    q = (1 - t) ** 2 * p[0] + 2 * t * (1 - t) * mid + t ** 2 * p[2]
    path = blob(q, False)
    r = (r0 + r1) / 2
    cv.drawPath(path, ink(ik.line(base), 2 * r + 2 * w))
    cv.drawPath(path, ink(ik.c(base), 2 * r))
    s = skia.Path(path)
    s.offset(-ik.dir[0] * r * .40, -ik.dir[1] * r * .30)
    cv.save()
    body = skia.Path()
    ink(ik.c(base), 2 * r).getFillPath(path, body)
    cv.clipPath(body, skia.ClipOp.kIntersect, True)
    s.offset(-ik.dir[0] * r * .55, -ik.dir[1] * r * .45)
    cv.drawPath(s, ink(ik.dark(base), 1.5 * r))
    cv.restore()


def ellipse_pts(cx, cy, rx, ry, rot=0.0, n=14):
    a = np.linspace(0, 2 * math.pi, n, endpoint=False)
    x, y = np.cos(a) * rx, np.sin(a) * ry
    c, s = math.cos(rot), math.sin(rot)
    return np.c_[cx + x * c - y * s, cy + x * s + y * c]


class HeadView:
    """Maps face coordinates (longitude, latitude on a sphere) to the page for the current head turn."""

    def __init__(self, centre, R, turn, pitch, roll, squash):
        self.c, self.R, self.turn, self.pitch, self.roll = centre, R, turn, pitch, roll
        self.sx, self.sy = R * 1.06 / math.sqrt(squash), R * .97 * squash

    def at(self, lon, lat, r=1.0):
        """Returns page x, y and facing (1 = toward the camera, below 0 = hidden). lat is up-positive."""
        lon = lon + self.turn
        x, y, z = math.sin(lon) * math.cos(lat), math.sin(lat), math.cos(lon) * math.cos(lat)
        cp, sp = math.cos(self.pitch), math.sin(self.pitch)
        y, z = y * cp - z * sp, y * sp + z * cp
        x, y = x * r, y * r
        c, s = math.cos(self.roll), math.sin(self.roll)
        X, Y = x * self.sx, -y * self.sy
        return self.c[0] + X * c - Y * s, self.c[1] + X * s + Y * c, z


def draw_character(cv, ch: Character, act, i: int, cam, ci: int, ik: Ink, H: int, cam_yaw: float):
    """Frame i of the scene, frame ci of the camera. Returns a function that draws the near arm, so props can sit between."""
    d, a, pal = Dims(ch), ch.appearance, ch.appearance.palette
    xy, depth = cam.project(act.joints[i], ci)
    P = xy * H + np.array([cam.aspect * H / 2, H / 2])
    k = .5 / math.tan(math.radians(cam.fov[ci]) / 2) / max(.2, depth[J["chest"]]) * H        # pixels per metre
    w = max(1.0, min(H * .0052, k * d.H * .0085))
    face, sq = act.face[i], float(act.squash[i])
    turn_b = math.remainder(act.yaw[i] - cam_yaw - math.pi, 2 * math.pi)            # 0 = facing the camera
    lr = 1 if math.cos(turn_b) >= 0 else -1
    near = "r" if math.sin(turn_b) > 0 else "l"                                     # the side closer to the camera
    far = "l" if near == "r" else "r"
    drag = act.drag[i]
    dg = np.array([drag[0] * math.cos(cam_yaw - math.pi / 2) + drag[1] * math.sin(cam_yaw - math.pi / 2), -drag[2]]) * k
    r = d.limb * k
    limb_c = pal.fur
    hips, chest, neck, hc = (P[J[n]] for n in ("hips", "chest", "neck", "head"))
    turn_h = math.remainder(act.head[i, 0] - cam_yaw - math.pi, 2 * math.pi)
    hv = HeadView(hc, d.head * k, turn_h, -float(act.head[i, 1]) * 1.0, float(act.head[i, 2]) * lr, 1 + (sq - 1) * .7)
    axis = neck - hips
    L = max(1e-3, np.linalg.norm(axis))
    e = axis / L
    nrm = np.array([-e[1], e[0]])
    g = d.girth * k / math.sqrt(sq)

    def leg(s):
        pts = [P[J[s + "_hip"]], P[J[s + "_knee"]], P[J[s + "_foot"]]]
        limb(cv, pts, r * 1.12, r, limb_c, ik, w)
        fx = math.sin(turn_b)
        fp = float(act.foot_pitch[i, 0 if s == "l" else 1])
        rot = -fp * (1 if fx >= 0 else -1) * min(1, abs(fx) * 1.4)
        cx, cy = pts[2][0] + fx * r * 1.05, pts[2][1] + r * .18 + (1 - abs(fx)) * r * .15
        form(cv, blob(ellipse_pts(cx, cy, r * (1.45 + .75 * abs(fx)), r * 1.02, rot)), mix_hex(pal.fur, "#3A2030", .18), ik, w, r)

    def arm(s):
        pts = [P[J[s + "_sho"]], P[J[s + "_elb"]], P[J[s + "_hand"]]]
        limb(cv, pts, r * 1.0, r * .82, limb_c, ik, w)
        hx = pts[2]
        dr = pts[2] - pts[1]
        ang = math.atan2(dr[1], dr[0])
        th = np.array([math.cos(ang - 1.1 * (1 if s == "l" else -1)), math.sin(ang - 1.1 * (1 if s == "l" else -1))])
        form(cv, blob(ellipse_pts(*(hx + th * r * .95), r * .62, r * .42, math.atan2(th[1], th[0]))), pal.fur, ik, w, r)
        form(cv, blob(ellipse_pts(hx[0], hx[1], r * 1.34, r * 1.14, ang)), pal.fur, ik, w, r)

    def tail():
        if a.tail == "none":
            return
        back = hips - np.array([math.sin(turn_b), 0]) * g * 1.02 + np.array([0, -g * .12])
        if a.tail == "puff":
            c = back + dg * .35
            form(cv, blob([c + np.array([math.cos(q), math.sin(q)]) * g * (.40 if j % 2 else .52) for j, q in enumerate(np.linspace(0, 2 * math.pi, 14, endpoint=False))]), pal.belly, ik, w, g * .5)
        else:
            tip = back + np.array([-math.sin(turn_b) * g * 1.5, -g * .9]) + dg
            limb(cv, [back, back + np.array([-math.sin(turn_b) * g, g * .35]) + dg * .5, tip], r, r * .6, pal.fur, ik, w)

    def torso():
        # pear: narrow shoulders, wide hips; built along the spine so it bends with the lean
        prof = [(-.40, .60), (-.18, .93), (.15, 1.0), (.48, .84), (.80, .62), (1.05, .42)]
        L_, R_ = [], []
        for v, q in prof:
            base = hips + axis * v + np.array([0, 0])
            L_.append(base + nrm * g * q)
            R_.append(base - nrm * g * q)
        path = blob([*L_, *R_[::-1]])
        form(cv, path, pal.fur, ik, w, g)
        vis = math.cos(turn_b)
        cv.save()
        cv.clipPath(path, skia.ClipOp.kIntersect, True)
        if vis > -.35:
            c = hips + axis * .20 + np.array([math.sin(turn_b) * g * .62, 0])
            bp = blob(ellipse_pts(c[0], c[1], g * .66 * max(.25, (vis + .5) / 1.5), max(L * .50, g * .7), math.atan2(e[1], e[0]) + math.pi / 2))
            form(cv, bp, pal.belly, ik, w * .6, g, line=False)
        if a.clothing == "vest":
            for s in (-1, 1):
                c0 = math.sin(turn_b) * g * .62
                inner = [hips + axis * v + np.array([c0 + s * g * q * max(.2, vis), 0]) for v, q in ((1.1, .10), (.6, .34), (.15, .52), (-.12, .56))]
                outer = [hips + axis * v + nrm * -s * g * 1.5 for v in (-.16, 1.1)]
                vp = skia.Path()
                vp.moveTo(*map(float, inner[0]))
                for q in inner[1:]:
                    vp.lineTo(*map(float, q))
                for q in outer:
                    vp.lineTo(*map(float, q))
                vp.close()
                if vis > -.2:
                    form(cv, vp, pal.accent, ik, w * .8, g)
            if vis <= -.2:
                cv.drawPath(path, fill(ik.c(pal.accent)))
        cv.restore()
        cv.drawPath(path, ink(ik.line(pal.fur), w))

    def scarf():
        if a.clothing != "scarf":
            return
        n0 = neck + e * -g * .10
        s = -1 if math.sin(turn_b) > 0 else 1
        t0 = n0 + np.array([s * g * .55, g * .15])
        lag = dg * 1.3
        for off, ln in ((0, 1.15), (.28, .85)):
            a0 = t0 + np.array([0, off * g * .3])
            tail_p = [a0, a0 + np.array([s * g * .28, g * .45]) + lag * .5, a0 + np.array([s * g * .30, g * ln]) + lag]
            path = blob([tail_p[0] + (-g * .16, 0), tail_p[1] + (-g * .20, 0), tail_p[2] + (-g * .22, 0), tail_p[2] + (g * .20, g * .05), tail_p[1] + (g * .18, 0), tail_p[0] + (g * .16, 0)])
            form(cv, path, pal.accent, ik, w * .85, g * .4)
        form(cv, blob(ellipse_pts(n0[0], n0[1], g * .84, g * .30, math.atan2(nrm[1], nrm[0]) if nrm[0] > 0 else math.atan2(-nrm[1], -nrm[0]))), pal.accent, ik, w, g * .5)

    draw_ears = lambda front: ears(cv, hv, a, pal, ik, w, dg, front)
    tail_front = math.cos(turn_b) < -.2
    if not tail_front:
        tail()
    if math.cos(turn_b) < .92:
        arm(far)
    leg(far)
    leg(near)
    torso()
    if tail_front:
        tail()
    scarf()
    draw_ears(False)
    draw_head(cv, hv, a, pal, ik, w, face, dg)
    draw_ears(True)
    if math.cos(turn_b) >= .92:
        arm(far)
    return lambda: arm(near)


def mix_hex(a, b, t):
    return "#%02X%02X%02X" % tuple(int(round(v * 255)) for v in mix(a, b, t))


def ears(cv, hv, a, pal, ik, w, dg, front):
    R = hv.R
    for s in (-1, 1):
        lon, lat = {"long": (1.22, .80), "round": (.80, .82), "pointed": (.68, .88), "horns": (.62, .95), "none": (0, 0)}[a.ears]
        x, y, z = hv.at(s * lon, lat, .96)
        if a.ears == "none" or (z > .32) != front:
            continue
        side = np.sign(x - hv.c[0]) or s
        b = np.array([x, y])
        if a.ears == "long":
            tip = b + np.array([side * R * .62, R * .88]) + dg * 1.6
            knee = b + np.array([side * R * .62, -R * .30]) + dg * .5
            q = np.array([(1 - t) ** 2 * b + 2 * t * (1 - t) * knee + t * t * tip for t in np.linspace(0, 1, 7)])
            wd = R * np.array([.17, .22, .27, .31, .32, .27, .12])
            tan = np.gradient(q, axis=0)
            nn = np.c_[-tan[:, 1], tan[:, 0]] / np.maximum(np.linalg.norm(tan, axis=1), 1e-6)[:, None]
            path = blob([*(q + nn * wd[:, None]), *(q - nn * wd[:, None])[::-1]])
            form(cv, path, pal.fur, ik, w, R * .35)
            inner = blob([*(q + nn * wd[:, None] * .5)[1:], *(q - nn * wd[:, None] * .5)[1:][::-1]])
            cv.drawPath(inner, fill(ik.c(mix_hex(pal.belly, "#E88A7A", .45))))
        elif a.ears == "round":
            c = b + np.array([side * R * .22, -R * .22]) + dg * .3
            form(cv, blob(ellipse_pts(*c, R * .38, R * .38)), pal.fur, ik, w, R * .3)
            cv.drawPath(blob(ellipse_pts(*c, R * .22, R * .22)), fill(ik.c(mix_hex(pal.belly, "#E88A7A", .45))))
        else:
            horn = a.ears == "horns"
            hgt, wd = (.52, .19) if horn else (.72, .32)
            tip = b + np.array([side * R * (.30 if horn else .22), -R * hgt]) + dg * (0 if horn else .4)
            path = blob([b + (-R * wd, R * .10), (b + tip) / 2 + (-R * wd * .62 + side * R * .10, 0), tip, (b + tip) / 2 + (R * wd * .62 + side * R * .10, 0), b + (R * wd, R * .10)])
            form(cv, path, "#F1E3C0" if horn else pal.fur, ik, w, R * .22)


def brow(cv, hv, a, pal, ik, w, R, s, get, lid):
    tilt = get("brow_tilt")
    bh = .47 + .16 * get("brow_h") + (get("asym") * .20 if s > 0 else 0) + (.04 if lid > 1 else 0)
    i0, i1 = hv.at(s * .16, bh - tilt * .15), hv.at(s * .66, bh + tilt * .10)
    m0 = hv.at(s * .42, bh + .10 - .02 * tilt)
    if min(i0[2], i1[2]) > -.05:
        cv.drawPath(blob([i0[:2], m0[:2], i1[:2]], False), ink(mix(ik.line(pal.fur), pal.nose, .3), max(w * 1.7, R * .070 * a.brow) * (.6 if ik.anime else 1)))


def draw_head(cv, hv: HeadView, a, pal, ik, w, f, dg):
    R, get = hv.R, lambda key: float(f[FI[key]])
    turn = math.remainder(hv.turn, 2 * math.pi)
    openness = get("m_open")
    # the jaw drops with the mouth, cheeks lift with the smile
    pts = []
    for q in np.linspace(0, 2 * math.pi, 18, endpoint=False):
        x, y = math.sin(q), -math.cos(q)
        jaw = max(0, y) ** 2 * (.10 * openness)
        cheek = .06 * math.exp(-((y - .32) / .28) ** 2) * (1 + .5 * get("cheek"))
        X, Y = x * hv.sx * (1 + cheek), y * hv.sy * (1 + jaw)
        c, s = math.cos(hv.roll), math.sin(hv.roll)
        pts.append((hv.c[0] + X * c - Y * s, hv.c[1] + X * s + Y * c))
    head = blob(pts)
    if a.topper in ("tuft", "sprout"):
        topper(cv, hv, a, pal, ik, w, dg)
    form(cv, head, pal.fur, ik, w, R * .85)
    if math.cos(turn) < -.45:
        return
    cv.save()
    cv.clipPath(head, skia.ClipOp.kIntersect, True)
    mx, my, mz = hv.at(0, -.42)
    if mz > -.2:
        form(cv, blob(ellipse_pts(mx, my + R * .04, R * .58 * max(.45, mz), R * .40, hv.roll)), pal.belly, ik, w * .6, R * .5, line=False)
    ck = get("cheek")
    if ck > .05:
        for s in (-1, 1):
            x, y, z = hv.at(s * .88, -.22)
            if z > .15:
                cv.drawPath(blob(ellipse_pts(x, y, R * .17 * z, R * .11)), fill("#FF7B7B", .42 * min(1, ck)))
    cv.restore()
    # eyes
    lid = get("lid")
    for s in (-1, 1):
        x, y, z = hv.at(s * .40, .10)
        if z < .12:
            continue
        fx = max(.32, z) ** .8
        rx, ry = R * .245 * fx, R * .32 * (1 + .12 * max(0, lid - 1))
        if ik.anime:
            from .anime2d import eye as anime_eye
            anime_eye(cv, ik, x, y, rx, ry, gaze=(math.sin(turn) * .45 + get("gaze_x"), get("gaze_y")), iris=pal.iris, lid=lid, tilt=get("brow_tilt"), smile=get("smile"), pupil=get("pupil"), w=w, skin=pal.fur, inner=-s)
            brow(cv, hv, a, pal, ik, w, R, s, get, lid)
            continue
        eye = blob(ellipse_pts(x, y, rx, ry, hv.roll))
        cv.drawPath(eye, fill("#FFFFFF"))
        cv.save()
        cv.clipPath(eye, skia.ClipOp.kIntersect, True)
        gx = x + (math.sin(turn) * .30 * rx) + get("gaze_x") * rx * .95
        gy = y - get("gaze_y") * -ry * .95
        pr = get("pupil")
        cv.drawCircle(gx, gy, R * .165 * min(1.15, pr), fill(ik.c(pal.iris)))
        cv.drawCircle(gx, gy, R * .108 * pr, fill("#16101E"))
        cv.drawCircle(gx - R * .050, gy - R * .065, R * .044, fill("#FFFFFF"))
        cv.drawCircle(gx + R * .045, gy + R * .055, R * .020, fill("#FFFFFF", .85))
        tilt = get("brow_tilt")
        if lid < .97:
            top = y - ry * 1.15 + ry * 2.2 * (1 - max(0, lid)) * .98
            sl = tilt * s * R * .10
            up = skia.Path()
            up.addPoly([skia.Point(x - rx * 1.5, y - ry * 2), skia.Point(x + rx * 1.5, y - ry * 2), skia.Point(x + rx * 1.5, top - sl), skia.Point(x - rx * 1.5, top + sl)], True)
            cv.drawPath(up, fill(ik.c(mix_hex(pal.fur, "#4A2A4A", .14))))
            cv.drawLine(x - rx * 1.5, top + sl, x + rx * 1.5, top - sl, ink(ik.line(pal.fur), w * 1.25))
        if get("smile") > .6 and lid > .1:                      # smiling cheeks push the lower lid up
            low = blob(ellipse_pts(x, y + ry * 1.75, rx * 1.7, ry * .95))
            cv.drawPath(low, fill(ik.c(pal.fur)))
            cv.drawPath(low, ink(ik.line(pal.fur), w * .8))
        cv.restore()
        cv.drawPath(eye, ink(ik.line(pal.fur), w))
        brow(cv, hv, a, pal, ik, w, R, s, get, lid)
    if a.glasses:
        for s in (-1, 1):
            x, y, z = hv.at(s * .40, .08, 1.04)
            if z > .1:
                cv.drawPath(blob(ellipse_pts(x, y, R * .33 * max(.35, z), R * .36)), ink("#2A2433", w * 1.5))
        p0, p1 = hv.at(-.12, .12, 1.05), hv.at(.12, .12, 1.05)
        cv.drawLine(p0[0], p0[1], p1[0], p1[1], ink("#2A2433", w * 1.5))
    mouth(cv, hv, pal, ik, w, f)
    nx, ny, nz = hv.at(0, -.13, 1.10)
    if nz > -.3:
        np_ = blob(ellipse_pts(nx, ny, R * .135, R * .095, hv.roll))
        cv.drawPath(np_, fill(ik.c(pal.nose)))
        cv.drawPath(np_, ink(ik.line(pal.nose), w * .7))
        cv.drawOval(skia.Rect.MakeXYWH(nx - R * .075, ny - R * .065, R * .075, R * .038), fill("#FFFFFF", .65))
    if a.topper == "cap":
        topper(cv, hv, a, pal, ik, w, dg)


def mouth(cv, hv, pal, ik, w, f):
    get = lambda key: float(f[FI[key]])
    op, wd, rn, th, tg, sm = (get(k) for k in ("m_open", "m_width", "m_round", "m_teeth", "m_tongue", "smile"))
    W = .43 * wd * (1 - .45 * rn) * (1 + .22 * max(0, sm))
    O = .40 * op
    up, lo = [], []
    for u in np.linspace(-1, 1, 9):
        arch = 1 - u * u
        corner = sm * .13 * (u * u)
        side = get("asym") * .09 * u                           # crooked smirk
        round_ = math.sqrt(max(0, arch))
        up.append(hv.at(u * W, -.47 + corner + side + O * .16 * arch))
        lo.append(hv.at(u * W, -.47 + corner + side - O * (.95 * round_) - (.012 if op > .03 else 0)))
    if min(p[2] for p in up) < -.25:
        return
    R = hv.R
    if op < .035:
        cv.drawPath(blob([p[:2] for p in up], False), ink(ik.line(pal.fur), w * 1.35))
        return
    path = blob([p[:2] for p in up] + [p[:2] for p in lo[1:-1]][::-1])
    cv.drawPath(path, fill("#5A1626"))
    cv.save()
    cv.clipPath(path, skia.ClipOp.kIntersect, True)
    if tg > .15 or op > .5:
        c = hv.at(0, -.47 - O * 1.02)
        cv.drawPath(blob(ellipse_pts(c[0], c[1], R * W * .72, R * O * .55 * (1 + .5 * tg))), fill("#E8636F"))
    if th > .15 or op > .55:
        t = skia.Path(blob([p[:2] for p in up], False))
        cv.drawPath(t, ink("#FFFDF5", R * (.10 + .10 * th)))
    cv.restore()
    cv.drawPath(path, ink(ik.line(pal.fur), w * 1.1))


def topper(cv, hv, a, pal, ik, w, dg):
    R = hv.R
    x, y, z = hv.at(0, 1.45, .98)
    b = np.array([x, y])
    if a.topper == "sprout":
        top = b + np.array([0, -R * .42]) + dg * .9
        cv.drawPath(blob([b, (b + top) / 2 + (R * .05, 0), top], False), ink(ik.line("#4E9A3A"), R * .09 + 2 * w))
        cv.drawPath(blob([b, (b + top) / 2 + (R * .05, 0), top], False), ink(ik.c("#4E9A3A"), R * .09))
        for s in (-1, 1):
            tip = top + np.array([s * R * .46, -R * .26]) + dg * .7
            m = (top + tip) / 2
            form(cv, blob([top, m + (-s * R * .04, -R * .20), tip, m + (s * R * .06, R * .12)]), "#6CC24A", ik, w, R * .2)
    elif a.topper == "tuft":
        for q in (-.30, 0, .30):
            tip = b + np.array([q * R * 1.1, -R * (.42 - abs(q) * .4)]) + dg * .7
            form(cv, blob([b + (q * R * .6 - R * .13, R * .10), (b + tip) / 2 + (q * R * .5 - R * .09, 0), tip, (b + tip) / 2 + (q * R * .5 + R * .10, 0), b + (q * R * .6 + R * .13, R * .10)]), pal.fur, ik, w, R * .15)
    elif a.topper == "cap":
        pts = [hv.at(l, .62)[:2] for l in np.linspace(-1.4, 1.4, 7)]
        form(cv, blob([*pts, hv.at(.9, 1.15, 1.08)[:2], hv.at(0, 1.5, 1.12)[:2], hv.at(-.9, 1.15, 1.08)[:2]]), pal.accent, ik, w, R * .5)
        br = [hv.at(l, .60)[:2] for l in (-.7, 0, .7)] + [hv.at(l, .46, 1.32)[:2] for l in (.55, 0, -.55)]
        form(cv, blob(br), pal.accent, ik, w, R * .2)

