"""Mode 1: draws a shot frame by frame with Skia and pipes it to FFmpeg."""
from __future__ import annotations
import math, subprocess
from pathlib import Path
import numpy as np
import skia
from ..config import settings
from ..schemas import Character, Scene
from . import backdrop2d as B
from .camera import Camera
from .draw2d import Ink, blob, col, draw_character, fill, form, ink, mix
from .sets import TIMES, pieces
from .skeleton import J, Dims


def draw_prop(cv, pg, scene, pid, pr, i, ik, H):
    p = next(q for q in scene.props if q.id == pid)
    x, y, k, d = pg.at(*pr["pos"][i])
    if d < .3:
        return
    r, a, w = p.size * k, float(pr["roll"][i]) * math.cos(float(pr["axis"][i])), max(1.0, H * .0045)
    c, s = math.cos(a), math.sin(a)
    rot = lambda u, v: (x + (u * c - v * s) * r, y + (u * s + v * c) * r)
    if p.kind == "mango":
        form(cv, blob([rot(*q) for q in ((-.98, .10), (-.72, -.62), (-.05, -.88), (.72, -.62), (1.06, .02), (.80, .62), (.10, .90), (-.68, .72))]), p.colour, ik, w, r)
        cv.save()
        cv.clipPath(blob([rot(*q) for q in ((-.98, .10), (-.72, -.62), (-.05, -.88), (.72, -.62), (1.06, .02), (.80, .62), (.10, .90), (-.68, .72))]), skia.ClipOp.kIntersect, True)
        cv.drawPath(blob([rot(*q) for q in ((.3, -.9), (1.2, -.8), (1.2, .4), (.7, .0))]), fill("#E4572E", .42))
        cv.restore()
        cv.drawLine(*rot(-.05, -.84), *rot(-.08, -1.14), ink("#6B4226", max(2, r * .14)))
        form(cv, blob([rot(*q) for q in ((-.06, -1.02), (.30, -1.42), (.86, -1.30), (.42, -1.02))]), "#5FB04A", ik, w * .9, r * .3)
        hx, hy = x - r * .38, y - r * .42
        cv.drawOval(skia.Rect.MakeXYWH(hx - r * .20, hy - r * .12, r * .40, r * .22), fill("#FFFFFF", .6))
    elif p.kind == "ball":
        form(cv, blob([rot(math.cos(q), math.sin(q)) for q in np.linspace(0, 2 * math.pi, 12, endpoint=False)]), p.colour, ik, w, r)
        cv.drawPath(blob([rot(-.95, 0), rot(0, .32), rot(.95, 0)], False), ink("#FFFFFF", r * .20))
    elif p.kind in ("box", "book"):
        h = 1.0 if p.kind == "box" else .28
        path = skia.Path()
        path.addPoly([skia.Point(*rot(u, v)) for u, v in ((-1, -h), (1, -h), (1, h), (-1, h))], True)
        form(cv, path, p.colour, ik, w, r)
        if p.kind == "box":
            cv.drawLine(*rot(-1, -.55), *rot(1, -.55), ink(ik.line(p.colour), w))
    else:
        cv.drawCircle(x, y, r * 3, skia.Paint(Shader=skia.GradientShader.MakeRadial(skia.Point(x, y), r * 3, [col("#FFE08A", .75), col("#FFE08A", 0)])))
        form(cv, blob([rot(-.6, .9), rot(-.75, -.3), rot(0, -.9), rot(.75, -.3), rot(.6, .9)]), p.colour, ik, w, r)


def shadow(cv, pg, x, y, r, h, c):
    px, py, k, d = pg.at(x, y, 0)
    if d > .3:
        f = 1 / (1 + h * 1.4)
        cv.drawOval(skia.Rect.MakeXYWH(px - r * k * f, py - r * k * .17 * f, 2 * r * k * f, r * k * .34 * f), fill(c, .30 * f))


def effects(cv, pg, bake, scene, i, t, H, surface_colour):
    """Dust, impact stars and speed lines, driven by the same events as the sound."""
    for e in bake.events:
        dt = t - e["t"]
        if not 0 <= dt < .75:
            continue
        who = bake.actors.get(e.get("who"))
        k0 = min(bake.n - 1, int(e["t"] * bake.fps))
        rng = np.random.default_rng(int(e["t"] * 1000))
        if (e["kind"] == "footstep" and e.get("gait") == "run") or e["kind"] in ("impact", "land"):
            big = 1 if e["kind"] == "footstep" else 2.4
            if dt > .28 * big or who is None:
                continue
            j = who.joints[k0]
            x0 = e.get("x", j[J["hips"], 0])
            for q in range(3 if big == 1 else 9):
                u = dt / (.28 * big)
                a = rng.uniform(-1, 1)
                x, y, k, d = pg.at(x0 + a * .30 * big * u, j[J["hips"], 1] - .05, .05 + .10 * big * u * rng.random())
                cv.drawCircle(x, y, k * .06 * big * (.5 + u) * rng.uniform(.6, 1.2), fill(surface_colour, .55 * (1 - u)))
        elif e["kind"] == "bonk" and who is not None:
            h = who.joints[i][J["head"]]
            top = Dims.head_top
            for q in range(5):
                a = q * 1.257 + dt * 7
                x, y, k, d = pg.at(h[0] + math.cos(a) * .36, h[1] + math.sin(a) * .20, h[2] + top + .10)
                r = k * .07 * min(1, dt * 12) * (1 - max(0, dt - .5) * 4)
                st = skia.Path()
                st.addPoly([skia.Point(x + math.cos(v * math.pi / 5 - math.pi / 2 + dt * 5) * r * (1 if v % 2 == 0 else .45), y + math.sin(v * math.pi / 5 - math.pi / 2 + dt * 5) * r * (1 if v % 2 == 0 else .45)) for v in range(10)], True)
                cv.drawPath(st, fill("#FFD93B"))
                cv.drawPath(st, ink("#5A3A10", max(1, H * .003)))


Dims.head_top = .32


def paint(scene: Scene, chars: dict[str, Character], bake, cam: Camera, i: int, ci: int, W: int, H: int, static: dict) -> np.ndarray:
    """One finished frame. i indexes the scene bake, ci the camera."""
    surf = static.setdefault("surface", skia.Surface(W, H))
    cv = surf.getCanvas()
    t = i / bake.fps
    pg = B.Page(cam, ci, W, H)
    top, bot, near, far, sun, shade, light = TIMES[scene.time]
    ik = Ink(shade, light=sun if scene.time != "night" else shade, tint={"morning": .05, "day": 0, "sunset": .16, "night": .42}[scene.time],
             light_dir=(.45, -.8) if scene.location != "room" else (-.4, -.8))
    wind = {"windy": 1.0, "rain": .5}.get(scene.weather, .15)
    f = cam.basis(ci)[2]
    cam_yaw = math.atan2(f[1], f[0])
    stage = static.setdefault("pieces", pieces(scene))
    # softened background layer: keeps attention on the actors in closer shots
    soft = max(0.0, (34 - float(cam.fov[ci])) * .10) * H / 720 + cam.dof * H / 300
    back = skia.Surface(W, H) if "back" not in static else static["back"]
    static["back"] = back
    bc = back.getCanvas()
    B.sky(bc, pg, scene.time, t)
    B.ground(bc, pg, scene, scene.time)
    ys = [a.joints[i][J["hips"], 1] for a in bake.actors.values()]
    front_y = min(ys) if ys else 0
    for q in stage:
        if q["y"] > max(ys, default=0) + .25:
            B.piece(bc, pg, q, ik, scene, scene.time, t, wind)
    cv.clear(0xFFFFFFFF)
    im = back.makeImageSnapshot()
    cv.drawImage(im, 0, 0, skia.SamplingOptions(), skia.Paint(ImageFilter=skia.ImageFilters.Blur(soft, soft, skia.TileMode.kClamp)) if soft > .3 else None)
    sh = mix(near, shade, .75)
    for c, a in bake.actors.items():
        d = Dims(chars[c])
        h = a.joints[i][J["hips"]]
        lie = 1 - min(1, abs(a.joints[i][J["head"], 2] - h[2]) / (d.torso * .8))
        shadow(cv, pg, *(h[:2] + (a.joints[i][J["head"], :2] - h[:2]) * .5 * lie), d.girth * (1.5 + 1.6 * lie), max(0, min(a.joints[i][J["l_foot"], 2], a.joints[i][J["r_foot"], 2]) - d.foot), sh)
    for pid, pr in bake.props.items():
        p = pr["pos"][i]
        shadow(cv, pg, p[0], p[1], next(q.size for q in scene.props if q.id == pid), p[2], sh)
    order = sorted(bake.actors, key=lambda c: -bake.actors[c].joints[i][J["hips"], 1])
    drawn = set()
    for c in order:
        a = bake.actors[c]
        for pid, pr in bake.props.items():                    # loose props behind this actor
            if pid not in drawn and pr["held"][i] == "" and pr["pos"][i][1] > a.joints[i][J["hips"], 1] + .12:
                draw_prop(cv, pg, scene, pid, pr, i, ik, H)
                drawn.add(pid)
        near_arm = draw_character(cv, chars[c], a, i, cam, ci, ik, H, cam_yaw)
        for pid, pr in bake.props.items():
            if pr["held"][i] == c:
                draw_prop(cv, pg, scene, pid, pr, i, ik, H)
                drawn.add(pid)
        near_arm()
    for pid, pr in bake.props.items():
        if pid not in drawn:
            draw_prop(cv, pg, scene, pid, pr, i, ik, H)
    effects(cv, pg, bake, scene, i, t, H, mix(far, "#FFFFFF", .45))
    for q in stage:
        if q["y"] <= max(ys, default=0) + .25 and q["y"] < front_y - .3:
            B.piece(cv, pg, q, ik, scene, scene.time, t, wind)
    B.weather(cv, W, H, scene.weather, t, wind)
    # vignette and warm light wash
    v = skia.GradientShader.MakeRadial(skia.Point(W / 2, H * .48), max(W, H) * .72, [col(shade, 0), col(shade, 0), col(shade, .26)], [0, .62, 1])
    cv.drawRect(skia.Rect.MakeWH(W, H), skia.Paint(Shader=v))
    return surf.makeImageSnapshot().toarray(colorType=skia.kRGBA_8888_ColorType)[:, :, :3]


def encoder(out: Path, W: int, H: int, fps: float) -> subprocess.Popen:
    """Lossless-looking intermediate; the final film is encoded once, at assembly."""
    return subprocess.Popen([settings.ffmpeg, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(fps), "-i", "-",
                             "-c:v", "libx264", "-preset", "veryfast", "-crf", "12", "-pix_fmt", "yuv420p", "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
                             "-vf", "scale=out_color_matrix=bt709:out_range=tv", str(out)], stdin=subprocess.PIPE)


def render_shot(scene, chars, bake, cam: Camera, a: int, b: int, size, out: Path, progress=lambda f: None, cancelled=lambda: False) -> Path:
    W, H = size
    tmp = out.with_suffix(".part.mp4")
    enc = encoder(tmp, W, H, bake.fps)
    static: dict = {}
    try:
        for i in range(a, b):
            if cancelled():
                raise InterruptedError("cancelled")
            enc.stdin.write(np.ascontiguousarray(paint(scene, chars, bake, cam, i, i - a, W, H, static)).tobytes())
            progress((i - a + 1) / (b - a))
        enc.stdin.close()
        if enc.wait():
            raise RuntimeError("FFmpeg could not encode the shot")
    except BaseException:
        enc.kill()
        enc.wait()
        tmp.unlink(missing_ok=True)
        raise
    tmp.replace(out)
    return out
