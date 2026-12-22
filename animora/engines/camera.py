"""Virtual cinematographer: turns a shot description into a camera transform for every frame."""
from __future__ import annotations
import math
from dataclasses import dataclass
import numpy as np
from ..schemas import Character, Shot
from .face import smooth
from .skeleton import J, Dims

FOV = {"establishing": 38, "wide": 36, "medium": 32, "two_shot": 32, "close_up": 26, "extreme_close_up": 22, "over_shoulder": 34}   # vertical degrees


@dataclass
class Camera:
    eye: np.ndarray        # n, 3
    look: np.ndarray       # n, 3
    fov: np.ndarray        # n, vertical, degrees
    focus: np.ndarray      # n, focus distance in metres
    dof: float
    aspect: float

    def basis(self, i: int):
        f = self.look[i] - self.eye[i]
        f = f / np.linalg.norm(f)
        r = np.cross(f, [0, 0, 1.0])
        r = r / np.linalg.norm(r)
        return r, np.cross(r, f), f

    def project(self, p: np.ndarray, i: int):
        """World points -> (x right, y down) in frame heights from the centre, and depth."""
        r, u, f = self.basis(i)
        q = np.atleast_2d(p) - self.eye[i]
        z = q @ f
        k = .5 / math.tan(math.radians(self.fov[i]) / 2)
        zz = np.maximum(z, .05)
        return np.c_[q @ r / zz * k, -(q @ u) / zz * k], z


def plan(shot: Shot, bake, chars: dict[str, Character], a: int, b: int, aspect: float, widen: float = 1.0) -> Camera:
    """Frames a..b (exclusive) of the scene bake."""
    n = max(1, b - a)
    ids = list(bake.actors)
    subj = shot.subject if shot.subject in bake.actors else ids[0]
    D = {c: Dims(chars[c]) for c in ids}
    seg = {c: bake.actors[c].joints[a:b] for c in ids}
    if n and len(seg[subj]) < n:
        n = len(seg[subj])
    t = np.arange(n) / bake.fps
    u = np.linspace(0, 1, n)
    ease = u * u * (3 - 2 * u)
    fov = FOV[shot.type]
    head = seg[subj][:, J["head"]]
    d = D[subj]
    group = shot.type in ("establishing", "wide", "two_shot")
    moving = np.ptp(seg[subj][:, J["hips"], 0]) > .8 if n > 1 else False
    if group:
        lo = np.min([seg[c][:, :, 0].min(axis=1) - D[c].head * 1.3 for c in ids], axis=0)
        hi = np.max([seg[c][:, :, 0].max(axis=1) + D[c].head * 1.3 for c in ids], axis=0)
        top = np.max([seg[c][:, J["head"], 2] + D[c].head * 1.9 for c in ids], axis=0)
        for p in bake.props.values():
            f = np.asarray(p["pos"][a:b])
            near = np.abs(f[:, 0] - (lo + hi) / 2) < 4
            lo, hi = np.where(near, np.minimum(lo, f[:, 0] - .3), lo), np.where(near, np.maximum(hi, f[:, 0] + .3), hi)
            top = np.maximum(top, np.where(near, f[:, 2] + .3, 0))
        y = np.mean([seg[c][:, J["hips"], 1] for c in ids], axis=0)
        if shot.move != "track":                       # one steady frame that holds everything that happens
            lo, hi, top = np.full(n, lo.min()), np.full(n, hi.max()), np.full(n, top.max())
            y = np.full(n, y.mean())
        room = {"establishing": 1.38, "wide": 1.14, "two_shot": 1.04}[shot.type]
        tall = top * room * (1.12 if shot.type != "two_shot" else 1.0)
        size = np.maximum(tall, (hi - lo) * room * 1.06 / aspect)
        look = np.c_[(lo + hi) / 2, y, np.maximum(top * .5, size * (.40 if shot.type != "establishing" else .36))]
    else:
        k = {"medium": max(d.H * .84, d.head * 4.6), "close_up": d.head * 4.1, "extreme_close_up": d.head * 2.15, "over_shoulder": d.head * 5.2}[shot.type]
        size = np.full(n, k)
        look = head.copy()
        # headroom: the eyes sit on the upper third
        look[:, 2] -= size * {"medium": .15, "close_up": -.02, "extreme_close_up": .0, "over_shoulder": .08}[shot.type] - (d.head * .35 if shot.type == "medium" else 0)
        # looking room, on the side the character faces
        fx = np.cos(bake.actors[subj].head[a:b, 0])
        look[:, 0] += smooth((fx * size * .10 * min(aspect, 1.2))[:, None], bake.fps * .5)[:, 0]
        if aspect < 1:
            size = np.maximum(size, d.head * 2.7 / aspect)
        if not moving and shot.move != "track":
            look[:] = np.median(look, axis=0) * .8 + smooth(look, bake.fps * .6) * .2
        else:
            size = size * 1.12
    look = smooth(look, bake.fps * (.22 if moving or shot.move == "track" else .5))
    size = smooth(size[:, None], bake.fps * .4)[:, 0] * widen
    az, el = np.full(n, math.radians(shot.azimuth)), np.full(n, {"eye": .05, "low": -.02, "high": .42}[shot.height])
    if group and shot.height == "eye":
        el += .07
    m = shot.move
    if m == "push_in":
        size = size * (1.14 - .22 * ease)
    elif m == "pull_out":
        size = size * (.92 + .26 * ease)
    elif m == "crane_up":
        el += .02 + .30 * ease
        size = size * (1 + .10 * ease)
    elif m == "orbit":
        az += math.radians(26) * (ease - .5)
    elif m == "pan":
        look[:, 0] += size * aspect * .22 * (ease - .5)
    elif m == "tilt":
        look[:, 2] += size * .30 * (.5 - ease)
    dist = size / 2 / math.tan(math.radians(fov) / 2)
    if shot.type == "over_shoulder" and len(ids) > 1:
        o = min((c for c in ids if c != subj), key=lambda c: np.linalg.norm(seg[c][0, 0] - seg[subj][0, 0]))
        away = seg[o][:, J["head"], :2].mean(0) - head[:, :2].mean(0)
        az[:] = np.clip(math.atan2(away[0], -min(away[1], -.35)), -.95, .95)
        dist = np.maximum(dist, np.linalg.norm(away) + 1.1)
    direction = np.c_[np.sin(az) * np.cos(el), -np.cos(az) * np.cos(el), np.sin(el)]
    eye = look + direction * dist[:, None]
    if shot.height == "low":
        eye[:, 2] = np.minimum(eye[:, 2], np.maximum(.16, look[:, 2] * .30))
    eye[:, 2] = np.maximum(eye[:, 2], .14)
    if m == "shake":
        q = np.exp(-t * 2.2) * d.H * .05
        look += np.c_[np.sin(t * 47) * q, 0 * q, np.sin(t * 61 + 1) * q]
    focus = np.linalg.norm(head - eye, axis=1)
    if m == "rack_focus" and len(ids) > 1:
        o = next(c for c in ids if c != subj)
        focus = np.linalg.norm(seg[o][:, J["head"]] - eye, axis=1) * (1 - ease) + focus * ease
    fw = np.full(n, float(fov))
    return Camera(eye, look, fw, focus, shot.depth_of_field, aspect)


def visible_fraction(cam: Camera, pts: np.ndarray) -> float:
    """Share of frames in which every given point (n, k, 3) is inside the frame."""
    ok = 0
    for i in range(len(cam.eye)):
        xy, z = cam.project(pts[i], i)
        ok += bool((np.abs(xy[:, 1]) < .5).all() and (np.abs(xy[:, 0]) < .5 * cam.aspect).all() and (z > 0).all())
    return ok / max(1, len(cam.eye))
