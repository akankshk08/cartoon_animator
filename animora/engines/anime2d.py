"""The anime look of the 2D mode: large layered eyes, fine lines, held poses, smears, speed lines and light."""
from __future__ import annotations
import math
import numpy as np
import skia
from .draw2d import blob, col, fill, ink, mix
from .skeleton import J

FAST = 1.5          # metres per second from which a body is drawn on every frame


def held(act, i: int, a: int, fps: float) -> int:
    """Acting is drawn on twos, the way anime is; quick movement is drawn on every frame."""
    if fps < 20 or (i - a) % 2 == 0:
        return i
    v = np.abs(act.joints[i, [J["hips"], J["l_hand"], J["r_hand"], J["head"]]] - act.joints[i - 1, [J["hips"], J["l_hand"], J["r_hand"], J["head"]]]).max() * fps
    return i if v > FAST else i - 1


def eye(cv, ik, x, y, rx, ry, *, gaze, iris, lid, tilt, smile, pupil, w, skin, inner, slit=False, lash="#1A1026", soft=False, human=False):
    """One anime eye. `inner` is the page direction of the nose, `tilt` lifts or lowers the lid as the brow does."""
    rx, ry = rx * (1.22 if human else 1.06), ry * (1.30 if human else 1.16)
    o, line = float(np.clip(lid, 0, 1.18)), mix(ik.line(skin), lash, .7)
    bottom = y + ry * .92
    if o < .14 or (smile > .75 and o < .55):                                             # closed: one confident curve, upward when happy
        s = -1 if smile > .45 else 1
        u = np.linspace(-1, 1, 9)
        cv.drawPath(blob(np.c_[x + rx * 1.02 * u, bottom - ry * .42 + s * ry * .34 * (1 - u ** 2) - (ry * .1 if s < 0 else 0)], False), ink(line, w * 2.3))
        return
    top, mid = bottom - 1.88 * ry * o, 0
    mid = (top + bottom) / 2 + ry * .06
    u = np.linspace(-1, 1, 13)
    arc, sl = np.maximum(0, 1 - np.abs(u) ** 2.5) ** .5, -tilt * inner * ry * .34
    up = np.c_[x + rx * u, mid + (top - mid) * arc + sl * u]
    lo = np.c_[x + rx * .94 * u, mid + (bottom - mid) * arc ** 1.2 + sl * u * .25]
    shape = blob([*up, *lo[1:-1][::-1]])
    cv.drawPath(shape, fill(ik.c("#FFFFFF")))
    cv.save()
    cv.clipPath(shape, skia.ClipOp.kIntersect, True)
    gx, gy, k = x + gaze[0] * rx * .62, y + ry * .02 + gaze[1] * ry * .62, min(1.12, .55 + .45 * pupil)
    a, b, base = rx * .74 * k, ry * .84 * k, ik.c(iris)
    box = skia.Rect.MakeXYWH(gx - a, gy - b, 2 * a, 2 * b)
    g = skia.GradientShader.MakeLinear([skia.Point(gx, gy - b), skia.Point(gx, gy + b)], [col(mix(base, "#0E0818", .74)), col(mix(base, "#0E0818", .18)), col(mix(base, "#FFFFFF", .46))], [0, .52, 1])
    cv.drawOval(box, skia.Paint(AntiAlias=True, Shader=g))
    cv.drawOval(box, ink(mix(base, "#0E0818", .82), max(1, w * .8)))
    pa, pb = (a * .16, b * .72) if slit else (a * .40, b * .46)
    cv.drawOval(skia.Rect.MakeXYWH(gx - pa * pupil, gy - pb * pupil - b * .04, 2 * pa * pupil, 2 * pb * pupil), fill("#0E0818"))
    cv.drawPath(blob([*(up + (0, ry * .26)), *(up[::-1] - (0, ry * .2))]), fill("#2A1C46", .30))      # the lid throws a shadow
    cv.drawOval(skia.Rect.MakeXYWH(gx - a * .72, gy - b * .72, a * .66, b * .56), fill("#FFFFFF"))
    cv.drawOval(skia.Rect.MakeXYWH(gx + a * .20, gy + b * .30, a * .36, b * .28), fill("#FFFFFF", .85))
    cv.restore()
    out = -inner
    tip = up[-1] if out > 0 else up[0]
    lashes = up if out > 0 else up[::-1]
    cv.drawPath(blob([*lashes, *(lashes[::-1] + np.c_[np.zeros(13), np.linspace(-1, 0, 13) * 0 - w * (1.0 + 2.6 * np.linspace(1, .25, 13))])]), fill(line))
    if not soft:
        cv.drawPath(blob([tip + (-out * rx * .10, -w * 2.6), tip + (out * rx * .30, -ry * .20), tip + (0, w * .8)]), fill(line))
    cv.drawPath(blob(lo[4:10], False), ink(line, w * .85, .75))


def streaks(cv, W, H, i, level, angle=0.0, colour="#FFFFFF", seed=5):
    """Speed lines behind a fast character; they change every second frame."""
    rng = np.random.default_rng(seed + i // 2)
    cv.save()
    cv.translate(W / 2, H / 2)
    cv.rotate(angle)
    for _ in range(int(26 + 34 * level)):
        y, x, n = rng.uniform(-.75, .75) * W * .6, rng.uniform(-.9, .6) * W, rng.uniform(.18, .75) * W
        h = rng.uniform(.0008, .0046) * H * (1 + level)
        cv.drawPath(blob([(x, y), (x + n * .5, y - h), (x + n, y), (x + n * .5, y + h)]), fill(colour, rng.uniform(.25, .7) * min(1, level * 1.2)))
    cv.restore()


def focus(cv, W, H, i, centre, level, colour="#FFFFFF"):
    """Lines that point at an impact or a shock."""
    rng = np.random.default_rng(71 + i // 2)
    R = math.hypot(W, H)
    path = skia.Path()
    for q in np.sort(rng.uniform(0, 2 * math.pi, 64)):
        r0, da = R * rng.uniform(.30, .44) * (1.15 - .25 * level), rng.uniform(.004, .016)
        path.addPoly([skia.Point(float(centre[0] + math.cos(v) * r), float(centre[1] + math.sin(v) * r)) for v, r in ((q, r0), (q - da, R), (q + da, R))], True)
    cv.drawPath(path, fill(colour, .78 * level))


def smear(cv, act, i, fps, project, colours, scale, H):
    """Fast hands and feet leave a drawn shape behind them, from where they were to where they are."""
    if i < 2:
        return
    for j, c, r in (("l_hand", colours[0], .060), ("r_hand", colours[0], .060), ("l_foot", colours[1], .055), ("r_foot", colours[1], .055)):
        p = act.joints[[i, i - 1, i - 2], J[j]]
        if np.linalg.norm(p[0] - p[1]) * fps < 4.2:
            continue
        q = np.array([project(v) for v in p])
        d = q[0] - q[1]
        n = np.array([-d[1], d[0]]) / max(1e-6, float(np.hypot(*d))) * r * scale
        if np.hypot(*d) < H * .012:
            continue
        tail = q[1] + (q[2] - q[1]) * .35
        cv.drawPath(blob([q[0] + n, q[1] + n * .75, tail, q[1] - n * .75, q[0] - n]), fill(c, .62))
        for s in (-.55, .1, .6):
            cv.drawPath(blob([q[0] + n * s, q[1] + n * s * .9, tail + n * s * .4], False), ink(mix(c, "#FFFFFF", .5), max(1, H * .0012), .8))


def light(cv, W, H, sun, time):
    """Air and light over the finished drawing: a warm glow from the sun's side, cooler shadows opposite."""
    if time == "night":
        stops = [col("#7FA6FF", .16), col("#7FA6FF", 0), col("#0A1030", .20)]
    else:
        stops = [col(mix(sun, "#FFFFFF", .3), .34 if time in ("sunset", "morning") else .20), col(sun, .02), col("#4A5AA8", .12)]
    g = skia.GradientShader.MakeLinear([skia.Point(W * .95, 0), skia.Point(W * .1, H)], stops, [0, .55, 1])
    cv.drawRect(skia.Rect.MakeWH(W, H), skia.Paint(Shader=g, BlendMode=skia.BlendMode.kSoftLight))
    if time in ("sunset", "morning"):
        g = skia.GradientShader.MakeRadial(skia.Point(W * .92, H * .02), W * .55, [col(sun, .30), col(sun, 0)], [0, 1])
        cv.drawRect(skia.Rect.MakeWH(W, H), skia.Paint(Shader=g, BlendMode=skia.BlendMode.kScreen))
