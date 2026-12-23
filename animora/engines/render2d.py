"""Mode 1: draws a shot frame by frame with Skia and pipes it to FFmpeg."""
from __future__ import annotations
import copy, math, subprocess
from pathlib import Path
import numpy as np
import skia
from ..config import settings
from ..schemas import Character, Scene
from . import anime2d, backdrop2d as B, puppet2d
from .camera import Camera, whole
from .creature2d import draw_creature
from .draw2d import Ink, col, draw_character, fill, ink, mix, rgb
from .figure_ink import draw_figure
from .props2d import draw_prop, glow
from .sets import TIMES, pieces
from .skeleton import J, Dims


def shadow(cv, pg, spots, c):
    """One soft shape under a body: spots are (x, y, radius, height above the ground)."""
    path, dark = skia.Path(), []
    path.setFillType(skia.PathFillType.kWinding)
    for x, y, r, h in spots:
        px, py, k, d = pg.at(x, y, 0)
        if d > .3:
            f = 1 / (1 + h * 1.4)
            path.addOval(skia.Rect.MakeXYWH(px - r * k * f, py - r * k * .17 * f, 2 * r * k * f, r * k * .34 * f))
            dark.append(f)
    if dark:
        cv.drawPath(path, fill(c, .30 * float(np.mean(dark))))


def effects(cv, pg, bake, chars, i, t, H, surface_colour):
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
                cv.drawCircle(x, y, min(H * .035, k * .06 * big * (.5 + u)) * rng.uniform(.6, 1.2), fill(surface_colour, .45 * (1 - u)))
        elif e["kind"] == "bonk" and who is not None:
            h = who.joints[i][J["head"]]
            top = Dims(chars[e["who"]]).head * 1.15
            for q in range(5):
                a = q * 1.257 + dt * 7
                x, y, k, d = pg.at(h[0] + math.cos(a) * .36, h[1] + math.sin(a) * .20, h[2] + top + .10)
                r = k * .07 * min(1, dt * 12) * (1 - max(0, dt - .5) * 4)
                st = skia.Path()
                st.addPoly([skia.Point(x + math.cos(v * math.pi / 5 - math.pi / 2 + dt * 5) * r * (1 if v % 2 == 0 else .45), y + math.sin(v * math.pi / 5 - math.pi / 2 + dt * 5) * r * (1 if v % 2 == 0 else .45)) for v in range(10)], True)
                cv.drawPath(st, fill("#FFD93B"))
                cv.drawPath(st, ink("#5A3A10", max(1, H * .003)))


def stacking(bake, chars, cam: Camera, i: int, ci: int) -> list[str]:
    """Who is drawn first, far to near. Where two bodies meet in the picture the depth of the parts that meet decides:
    a tail that points away belongs behind a neighbour even when its owner stands in front."""
    who = sorted(bake.actors, key=lambda c: -float(cam.project(bake.actors[c].joints[i, [J["hips"]]], ci)[1][0]))
    if len(who) < 2:
        return who
    pts = {c: cam.project(whole(bake.actors[c], i), ci) for c in who}
    wide = {c: max(Dims(chars[c]).girth, Dims(chars[c]).head * .7) for c in who}
    behind: dict[str, set] = {c: set() for c in who}                       # behind[a] = everybody who must be drawn before a
    for n, a in enumerate(who):
        for b in who[n + 1:]:
            (p, zp), (q, zq) = pts[a], pts[b]
            gap = np.linalg.norm(p[:, None] - q[None], axis=2)
            zoom = .5 / math.tan(math.radians(cam.fov[ci]) / 2)
            meet = (gap < zoom * (wide[a] / np.maximum(zp, .2)[:, None] + wide[b] / np.maximum(zq, .2)[None]) * .8) & (zp[:, None] > 0) & (zq[None] > 0)
            # the front of one against the front of the other, wherever they cross
            i1, i2 = np.flatnonzero(meet.any(axis=1)), np.flatnonzero(meet.any(axis=0))
            if not len(i1):                                                 # apart in the picture: the order does not matter
                continue
            if np.median([zp[meet[:, k]].min() - zq[k] for k in i2]) + np.median([zp[k] - zq[meet[k]].min() for k in i1]) < -.2:
                behind[a].add(b)
            else:
                behind[b].add(a)
    out: list[str] = []
    while len(out) < len(who):
        left = [c for c in who if c not in out]
        out.append(next((c for c in left if not (behind[c] - set(out))), left[0]))
    return out


def hand_of(look):
    """Which hand draws this character. The drawing style does not depend on the skeleton; "auto" picks the usual one for it."""
    style = look.drawing if look.drawing != "auto" else "toon" if look.rig == "toon" else "flowing"
    if style == "toon" and look.rig not in ("toon", "human", "biped"):         # that drawing knows two arms and two legs only
        style = "flowing"
    return {"toon": draw_character, "flowing": draw_figure, "jointed": draw_creature}[style]


def spoken(a, i: int, j: int):
    """A body may hold its drawing for two frames; the face never does, or the lips would trail the voice."""
    if i == j:
        return a
    b = copy.copy(a)
    b.face = a.face.copy()
    b.face[j] = a.face[i]
    return b


def effect_strength(look: str) -> float:
    """How strong speed and impact lines are. The calmer look is chosen when a finished shot flickers."""
    return .4 if look == "anime-soft" else 1.0


def background_blur(cam: Camera, ci: int, H: int) -> float:
    """Softness of the scenery in pixels: depends on the lens and on nothing else."""
    return max(0.0, (34 - float(cam.fov[ci])) * .10) * H / 720 + cam.dof * H / 300


def ink_of(scene: Scene, look: str) -> Ink:
    """Line, light and shade of a scene's time of day."""
    *_, sun, shade, _ = TIMES[scene.time]
    return Ink(shade, light=sun if scene.time != "night" else shade, tint={"morning": .05, "day": 0, "sunset": .16, "night": .42}[scene.time],
               light_dir=(.45, -.8) if scene.location != "room" else (-.4, -.8), look=look)


def people(canvas, scene: Scene, chars: dict[str, Character], bake, cam: Camera, i: int, ci: int, W: int, H: int, first: int, look: str = "cartoon", ik: Ink | None = None) -> None:
    """Bodies and objects in the order of the picture. canvas(name) gives the sheet for whoever is drawn next: the film uses one for
    everybody, the check of what is visible (idpass.py) takes a new one each time, so the two can never disagree about order or pose."""
    pg, ik = B.Page(cam, ci, W, H), ik or ink_of(scene, look)
    f = cam.basis(ci)[2]
    cam_yaw, anime = math.atan2(f[1], f[0]), look.startswith("anime")
    order, drawn = stacking(bake, chars, cam, i, ci), set()

    def thing(pid):
        draw_prop(canvas(pid), pg, scene, pid, bake.props[pid], i, ik, H)
        drawn.add(pid)
    far_of = lambda pr, o: float((pr["pos"][i] - bake.actors[o].joints[i, J["chest"]]) @ f)
    for c in order:
        a = bake.actors[c]
        for pid, pr in bake.props.items():                    # loose props behind this actor
            if pid not in drawn and pr["held"][i] == "" and ("by" in pr and f"|{c}|" in pr["by"][i] or pr["pos"][i][1] > a.joints[i][J["hips"], 1] + .12):
                thing(pid)
        j, ap = anime2d.held(a, i, first, bake.fps) if anime else i, chars[c].appearance
        k = .5 / math.tan(math.radians(cam.fov[ci]) / 2) / max(.3, float(cam.project(a.joints[i, [J["chest"]]], ci)[1][0])) * H
        for pid, pr in bake.props.items():                    # carried on the side away from the camera, and further away than this body
            o = pr["held"][i]
            if o in bake.actors and pid not in drawn and far_of(pr, o) > .55 * Dims(chars[o]).girth and far_of(pr, c) > .3 * Dims(chars[c]).girth:
                thing(pid)
        cv = canvas(c)
        anime2d.smear(cv, a, i, bake.fps, lambda v: pg.at(*v)[:2], (ik.c(ap.palette.fur), ik.c(ap.palette.cloth2 if ap.rig == "human" else ap.palette.fur)), k * Dims(chars[c]).H, H)
        a = spoken(a, i, j)
        near_arm = puppet2d.draw_puppet(cv, chars[c], a, j, cam, ci, H, (rgb(ik.light), ik.tint)) if puppet2d.ready(chars[c]) else hand_of(ap)(cv, chars[c], a, j, cam, ci, ik, H, cam_yaw)
        later = order[order.index(c) + 1:]                    # somebody painted later may still stand behind what this one holds out
        for pid, pr in bake.props.items():
            o = pr["held"][i]
            if o in order[:order.index(c) + 1] and pid not in drawn and not any(far_of(pr, n) < -Dims(chars[n]).girth for n in later):
                thing(pid)
        canvas(c)
        near_arm()
    for pid in bake.props:
        if pid not in drawn:
            thing(pid)


def scenery(stage: list[dict], bake, eye_y: float) -> tuple[list[dict], list[dict]]:
    """What grows in front of the people and what behind. Chosen once for a shot, from everybody's nearest and furthest place in the whole
    scene, or plants would come and go; and nothing right in front of the lens, where it would cover the people."""
    ys = [a.joints[:, J["hips"], 1] for a in bake.actors.values()]
    line, deep = min((float(y.min()) for y in ys), default=0), max((float(y.max()) for y in ys), default=0)
    return [q for q in stage if eye_y + .62 * (line - eye_y) < q["y"] < line - .3], [q for q in stage if q["y"] > deep + .25]


def paint(scene: Scene, chars: dict[str, Character], bake, cam: Camera, i: int, ci: int, W: int, H: int, static: dict, look: str = "cartoon") -> np.ndarray:
    """One finished frame. i indexes the scene bake, ci the camera."""
    surf = static.setdefault("surface", skia.Surface(W, H))
    cv = surf.getCanvas()
    t = i / bake.fps
    pg = B.Page(cam, ci, W, H)
    _, _, near, far, sun, shade, _ = TIMES[scene.time]
    ik = ink_of(scene, look)
    calm = effect_strength(look)
    anime, first = look.startswith("anime"), static.setdefault("first", i)
    wind = {"windy": 1.0, "rain": .5}.get(scene.weather, .15)
    stage = static.setdefault("pieces", pieces(scene))
    if "front" not in static:
        static["front"], static["behind"] = scenery(stage, bake, float(cam.eye[ci][1]))
    # softened background layer: keeps attention on the actors in closer shots
    blur = background_blur(cam, ci, H)
    back = skia.Surface(W, H) if "back" not in static else static["back"]
    static["back"] = back
    bc = back.getCanvas()
    B.sky(bc, pg, scene.time, t)
    B.ground(bc, pg, scene, scene.time)
    for q in static["behind"]:
        B.piece(bc, pg, q, ik, scene, scene.time, t, wind)
    cv.clear(0xFFFFFFFF)
    im = back.makeImageSnapshot()
    cv.drawImage(im, 0, 0, skia.SamplingOptions(), skia.Paint(ImageFilter=skia.ImageFilters.Blur(blur, blur, skia.TileMode.kClamp)) if blur > .3 else None)
    rush = {c: float(np.linalg.norm(a.joints[i, J["hips"]] - a.joints[max(0, i - 2), J["hips"]])) * bake.fps / 2 for c, a in bake.actors.items()} if anime else {}
    lead = max(rush, key=rush.get, default=None)
    if lead and rush[lead] > 2.6 and cam.fov[ci] < 40:
        v = bake.actors[lead].joints[i, J["hips"]] - bake.actors[lead].joints[max(0, i - 2), J["hips"]]
        anime2d.streaks(cv, W, H, i, calm * min(1, (rush[lead] - 2.6) / 2), math.degrees(math.atan2(-float(v @ cam.basis(ci)[1]), abs(float(v @ cam.basis(ci)[0])) + 1e-6)) * .6)
    hit = next((e for e in bake.events if e["kind"] in ("impact", "bonk", "punch") and 0 <= t - e["t"] < .30), None) if anime else None
    if hit:
        who = bake.actors.get(hit.get("who")) or next(iter(bake.actors.values()))
        px, py, *_ = pg.at(*who.joints[i, J["chest"]])
        anime2d.focus(cv, W, H, i, (px, py), calm * (1 - (t - hit["t"]) / .30))
    sh = mix(near, shade, .75)
    for c, a in bake.actors.items():
        d = Dims(chars[c])
        h, hd = a.joints[i][J["hips"]], a.joints[i][J["head"]]
        air = max(0, min(a.joints[i][J["l_foot"], 2], a.joints[i][J["r_foot"], 2]) - d.foot)
        if a.x_spine is not None:
            sp, snake = a.x_spine[i], d.family == "snake"
            row = np.stack([np.interp(np.linspace(0, len(sp) - 1, 40 if snake else 14), np.arange(len(sp)), sp[:, q]) for q in range(3)], axis=1)
            shadow(cv, pg, [(q[0], q[1], d.girth * (1.4 if snake else 1.25), max(0, q[2] - d.girth) if snake else air) for q in row], sh)
            continue
        lie = 1 - min(1, abs(hd[2] - h[2]) / (d.torso * .8))
        shadow(cv, pg, [(*(h[:2] + (hd[:2] - h[:2]) * .5 * lie), d.girth * (1.5 + 1.6 * lie), air)], sh)
    for pid, pr in bake.props.items():
        if pr["gone"][i] >= 1:
            continue
        p = pr["pos"][i]
        shadow(cv, pg, [(p[0], p[1], next(q.size for q in scene.props if q.id == pid), p[2])], sh)
    for p in scene.props:
        glow(cv, pg, p, bake.props[p.id]["pos"][i], float(bake.props[p.id]["gone"][i]))
    people(lambda name: cv, scene, chars, bake, cam, i, ci, W, H, first, look, ik)
    effects(cv, pg, bake, chars, i, t, H, mix(far, "#FFFFFF", .45))
    for q in static["front"]:
        B.piece(cv, pg, q, ik, scene, scene.time, t, wind)
    B.weather(cv, W, H, scene.weather, t, wind)
    if anime:
        anime2d.light(cv, W, H, sun, scene.time)
    # vignette and warm light wash
    v = skia.GradientShader.MakeRadial(skia.Point(W / 2, H * .48), max(W, H) * .72, [col(shade, 0), col(shade, 0), col(shade, .26)], [0, .62, 1])
    cv.drawRect(skia.Rect.MakeWH(W, H), skia.Paint(Shader=v))
    return surf.makeImageSnapshot().toarray(colorType=skia.kRGBA_8888_ColorType)[:, :, :3]


def encoder(out: Path, W: int, H: int, fps: float) -> subprocess.Popen:
    """Lossless-looking intermediate; the final film is encoded once, at assembly."""
    return subprocess.Popen([settings.ffmpeg, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(fps), "-i", "-",
                             "-c:v", "libx264", "-preset", "veryfast", "-crf", "12", "-pix_fmt", "yuv420p", "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
                             "-vf", "scale=out_color_matrix=bt709:out_range=tv", str(out)], stdin=subprocess.PIPE)


def render_shot(scene, chars, bake, cam: Camera, a: int, b: int, size, out: Path, progress=lambda f: None, cancelled=lambda: False, look: str = "cartoon") -> Path:
    W, H = size
    tmp = out.with_suffix(".part.mp4")
    enc = encoder(tmp, W, H, bake.fps)
    static: dict = {}
    try:
        for i in range(a, b):
            if cancelled():
                raise InterruptedError("cancelled")
            enc.stdin.write(np.ascontiguousarray(paint(scene, chars, bake, cam, i, i - a, W, H, static, look)).tobytes())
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
