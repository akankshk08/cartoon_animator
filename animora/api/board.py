"""Storyboard: the real timing and cameras of a project, plus quick pictures of any moment."""
from __future__ import annotations
import hashlib, threading
from collections import OrderedDict
from .. import production, store
from ..engines import render2d
from ..schemas import Project

_lock, _cache = threading.Lock(), OrderedDict()


def plan(p: Project) -> dict:
    """Runs voices, animation and cameras for the project (not the rendering) and keeps the last few results."""
    cast = store.cast(p)
    key = hashlib.sha256((p.model_dump_json() + "".join(c.model_dump_json() for c in cast.values())).encode()).hexdigest()[:16]
    with _lock:
        if key in _cache:
            _cache.move_to_end(key)
            return _cache[key]
        fixes, problems = [], []
        q = p.model_copy(deep=True)
        built, lines, total, _ = production.prepare(q, cast, store.folder(p.id), production.Control(), fixes, problems, {"motion": {}}, draft=True)
        _cache[key] = {"key": key, "built": built, "lines": lines, "total": total, "fixes": fixes, "problems": problems}
        while len(_cache) > 3:
            _cache.popitem(last=False)
        return _cache[key]


def summary(p: Project) -> dict:
    b, fps, stills = plan(p), p.output.fps, store.folder(p.id) / "stills"
    out = []
    for s in b["built"]:
        shown = [i["shot"].id for i in s["items"]]
        for it in s["items"]:
            out.append({"scene": s["scene"].id, "scene_title": s["scene"].title, "shot": it["shot"].model_dump(), "start": round(s["t0"] + it["a"] / fps, 2), "seconds": round((it["b"] - it["a"]) / fps, 2), "still": it["key"] if (stills / f"{it['key']}.png").exists() else None})
        for x in s["scene"].shots:
            if x.id not in shown:
                out.append({"scene": s["scene"].id, "scene_title": s["scene"].title, "shot": x.model_dump(), "start": None, "seconds": 0, "still": None})
    beats = {x.beat.id: [round(s["t0"] + x.t0, 3), round(s["t0"] + x.t1, 3)] for s in b["built"] for x in s["bake"].timed}
    voices = {k: v["lips"]["engine"] for k, v in b["lines"].items()}
    return {"key": b["key"], "total": round(b["total"], 2), "shots": out, "beats": beats, "voices": voices, "problems": b["problems"], "fixes": b["fixes"]}


def picture(p: Project, shot_id: str, at: float, width: int = 640) -> bytes | None:
    """A drawn layout frame. Exact in 2D; in the 3D modes it shows staging and camera, not the final look."""
    import cv2
    for s in plan(p)["built"]:
        for it in s["items"]:
            if it["shot"].id == shot_id:
                W, H = p.output.size
                k = width / max(W, H)
                w, h = int(W * k) // 2 * 2, int(H * k) // 2 * 2
                ci = min(it["b"] - it["a"] - 1, int((it["b"] - it["a"]) * at))
                img = render2d.paint(s["scene"], s["chars"], s["bake"], it["cam"], it["a"] + ci, ci, w, h, {})
                return cv2.imencode(".jpg", img[:, :, ::-1], [cv2.IMWRITE_JPEG_QUALITY, 86])[1].tobytes()
    return None


def portrait(ch, expression: str, view: str) -> bytes:
    """One character alone, for the library and the approval sheet."""
    import cv2, math
    import numpy as np
    from ..engines.camera import Camera
    from ..engines.performance import bake
    from ..engines.skeleton import Dims
    from ..schemas import Beat, Scene
    sc = Scene(id="portrait", location="room", marks={ch.id: (0, 0)}, beats=[Beat(id="p", kind="pause", character=ch.id, duration=.6, emotion=expression)])
    b = bake(sc, {ch.id: ch}, {}, 24)
    d, i = Dims(ch), min(b.n - 1, 11)
    ang = {"front": 0, "side": 80, "back": 178, "three": 28}[view]
    look = np.array([[0, 0, d.H * .54]])
    r = d.H * 3.1
    eye = look + np.array([[math.sin(math.radians(ang)) * r, -math.cos(math.radians(ang)) * r, .12]])
    cam = Camera(eye, look, np.array([24.0]), np.array([r]), 0.0, .8)
    img = render2d.paint(sc, {ch.id: ch}, b, cam, i, 0, 384, 480, {})
    return cv2.imencode(".jpg", img[:, :, ::-1], [cv2.IMWRITE_JPEG_QUALITY, 88])[1].tobytes()
