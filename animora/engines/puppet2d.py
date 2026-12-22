"""Layered artwork as a cut-out puppet: the user's own drawing, one PNG per body part, moved by the shared performance.
Joints are found from where neighbouring layers overlap, so no rigging program is needed."""
from __future__ import annotations
import math
from functools import lru_cache
from pathlib import Path
import numpy as np
import skia
from PIL import Image
from ..config import settings
from .face import FI
from .skeleton import J, Dims, unit

# part -> (joint it turns around, the part it hangs on)
CHAIN = {"near_arm": "body", "near_forearm": "near_arm", "far_arm": "body", "far_forearm": "far_arm", "near_leg": "body", "near_shin": "near_leg", "far_leg": "body", "far_shin": "far_leg", "head": "body", "tail": "body"}
FACE = ("eyes_open", "eyes_closed", "mouth_closed", "mouth_small", "mouth_open", "mouth_round")
PARTS = ("body", *CHAIN, *FACE)
REQUIRED = ("body", "head")


def folder(cid: str) -> Path:
    return settings.data / "characters" / cid / "layers"


def ready(ch) -> bool:
    return bool(ch.art) and set(REQUIRED) <= set(ch.art.parts) and ch.appearance.rig != "snake" and all((folder(ch.id) / f"{p}.png").exists() for p in REQUIRED)


@lru_cache(maxsize=16)
def art(where: str, version: str) -> dict:
    """Pictures, their alpha masks and the joints between them, in picture pixels."""
    pics, mask = {}, {}
    for p in PARTS:
        f = Path(where) / f"{p}.png"
        if f.exists():
            with Image.open(f) as im:
                px = np.asarray(im.convert("RGBA")).copy()             # own pixels: Skia would only point at the file's bytes, which Python frees
            mask[p] = px[:, :, 3] > 40
            px[:, :, :3] = px[:, :, :3].astype(np.uint16) * px[:, :, 3:] // 255
            pics[p] = skia.Image.fromarray(px, colorType=skia.kRGBA_8888_ColorType, copy=True)
    h = {}
    for c, p in CHAIN.items():
        if c in mask and p in mask:
            h[c] = overlap(mask[c], mask[p])
    for c in ("near_arm", "far_arm", "near_leg", "far_leg"):         # an arm lies over the body along its whole length: its joint is the end away from the elbow
        if c in h:
            low = next((q for q, p in CHAIN.items() if p == c and q in h), None)
            P = np.argwhere(mask[c])[:, ::-1].astype(float)
            end = far_end(mask[c], h[low]) if low else P[P[:, 1] <= np.quantile(P[:, 1], .03)].mean(axis=0)
            other = h[low] if low else far_end(mask[c], end)
            long = max(1.0, float(np.linalg.norm(other - end)))
            h[c] = end + (other - end) / long * min(.4 * long, len(P) / long / 2)
    ys = np.flatnonzero(np.any([m.any(axis=1) for q, m in mask.items() if q not in FACE], axis=0))
    return {"pics": pics, "pivot": h, "tip": {c: far_end(mask[c], h[c]) for c in h}, "top": float(ys[0]), "foot": float(ys[-1]), "mid": float(np.flatnonzero(mask["body"].any(axis=0)).mean())}


def overlap(a, b) -> np.ndarray:
    """Middle of the area two layers share; if they only touch or stand apart, the point between their nearest edges."""
    y, x = np.nonzero(a & b)
    if len(x) > 20:
        return np.array([x.mean(), y.mean()])
    A, B = (np.argwhere(m)[:: max(1, int(m.sum()) // 700), ::-1].astype(float) for m in (a, b))
    d = np.linalg.norm(A[:, None] - B[None], axis=2)
    i, k = np.unravel_index(int(d.argmin()), d.shape)
    return (A[i] + B[k]) / 2


def far_end(m, pivot) -> np.ndarray:
    P = np.argwhere(m)[:: max(1, int(m.sum()) // 3000), ::-1].astype(float)
    d = np.linalg.norm(P - pivot, axis=1)
    return P[d >= np.quantile(d, .97)].mean(axis=0)


def affine(a, b, A, B, wide: float) -> skia.Matrix:
    """Takes the drawn segment a-b to A-B on the page. Length follows the segment; thickness keeps the character's scale; wide < 0 mirrors."""
    u, U = unit(np.r_[b - a, 0], (0, 1, 0))[:2], unit(np.r_[B - A, 0], (0, 1, 0))[:2]
    n, N = np.array([-u[1], u[0]]), np.array([-U[1], U[0]])
    long = np.linalg.norm(B - A) / max(1e-6, np.linalg.norm(b - a))
    M = np.outer(U, u) * long + np.outer(N, n) * wide
    t = A - M @ a
    return skia.Matrix.MakeAll(M[0, 0], M[0, 1], t[0], M[1, 0], M[1, 1], t[1], 0, 0, 1)


def draw_puppet(cv, ch, act, i, cam, ci, H, tint=None):
    """Draws everything behind a held object and returns a function that draws the near arm, as the other character painters do."""
    S, d, j = art(str(folder(ch.id)), ch.art.version), Dims(ch), act.joints[i]
    W = H * cam.aspect
    q, z = cam.project(j, ci)
    P = q * H + [W / 2, H / 2]
    k = .5 / math.tan(math.radians(cam.fov[ci]) / 2) / max(.2, float(z[J["chest"]])) * H * d.H / max(1.0, S["foot"] - S["top"])
    right = cam.basis(ci)[0]
    yaw = float(act.yaw[i])
    going = 1 if math.cos(yaw) * right[0] + math.sin(yaw) * right[1] >= 0 else -1
    flip = going * (1 if ch.art.faces == "right" else -1)
    near, far = ("r", "l") if going > 0 else ("l", "r")
    paint = skia.Paint(AntiAlias=True)
    if tint is not None and tint[1] > 0:
        c, a = tint
        paint.setColorFilter(skia.ColorFilters.Blend(skia.Color4f(*c, a), skia.BlendMode.kSrcATop))
    smooth = skia.SamplingOptions(skia.FilterMode.kLinear, skia.MipmapMode.kLinear)
    pics, piv, tip = S["pics"], S["pivot"], S["tip"]

    def show(part, m):
        if part in pics:
            cv.save()
            cv.concat(m)
            cv.drawImage(pics[part], 0, 0, smooth, paint)
            cv.restore()

    hips, neck = (P[J["l_hip"]] + P[J["r_hip"]]) / 2, P[J["neck"]]
    rest_neck = piv.get("head", np.array([S["mid"], S["top"]]))
    legs = [piv[p] for p in ("near_leg", "far_leg") if p in piv]
    rest_hip = np.mean(legs, axis=0) if legs else np.array([S["mid"], S["foot"]])
    body = affine(rest_hip, rest_neck, hips, neck, k * flip)

    def limb(which, upper, lower, a, b, c):
        """A limb starts where the body carries its joint, so it never comes off."""
        if upper not in piv:
            return
        A = body.mapXY(*piv[upper])
        A = np.array([A.x(), A.y()])
        if lower in piv:
            B = A + (P[J[f"{which}_{b}"]] - P[J[f"{which}_{a}"]])
            show(upper, affine(piv[upper], piv[lower], A, B, k * flip))
            show(lower, affine(piv[lower], tip[lower], B, end_of(which, c, B, tip[lower] - piv[lower]), k * flip))
        else:
            show(upper, affine(piv[upper], tip[upper], A, end_of(which, c, A, tip[upper] - piv[upper]), k * flip))

    def end_of(which, c, start, rest):
        E = P[J[f"{which}_{c}"]]
        if c == "foot":                                              # the drawing includes the foot, so its tip reaches past the ankle
            return E + unit(np.r_[E - start, 0], (0, 1, 0))[:2] * d.foot * k * (S["foot"] - S["top"]) / d.H
        return start + unit(np.r_[E - start, 0], (0, 1, 0))[:2] * np.clip(np.linalg.norm(E - start), .55 * k * np.linalg.norm(rest), 1.25 * k * np.linalg.norm(rest))

    limb(far, "far_arm", "far_forearm", "sho", "elb", "hand")
    limb(far, "far_leg", "far_shin", "hip", "knee", "foot")
    if "tail" in piv:
        A = body.mapXY(*piv["tail"])
        A = np.array([A.x(), A.y()])
        r = (tip["tail"] - piv["tail"]) * k * [flip, 1]
        w = .22 * math.sin(i * .16) + float(act.drag[i] @ right) * .5
        B = A + np.array([r[0] * math.cos(w) - r[1] * math.sin(w), r[0] * math.sin(w) + r[1] * math.cos(w)])
        show("tail", affine(piv["tail"], tip["tail"], A, B, k * flip))
    show("body", body)
    limb(near, "near_leg", "near_shin", "hip", "knee", "foot")
    # the head keeps its own shape: it only turns, nods and squashes
    f = act.face[i]
    tilt = (-float(act.head[i, 1]) * going * -.55) + float(act.head[i, 2]) * going
    at = body.mapXY(*rest_neck)
    c, s, sq = math.cos(tilt), math.sin(tilt), float(act.squash[i]) ** .5
    up = np.array([s, -c]) * k * sq * 100
    A = np.array([at.x(), at.y()])
    head = affine(rest_neck, rest_neck - [0, 100], A, A + up, k * flip / sq)
    show("head", head)
    shut = f[FI["lid"]] < .32 and "eyes_closed" in pics
    show("eyes_closed" if shut else "eyes_open", head)
    o, rnd = float(f[FI["m_open"]]), float(f[FI["m_round"]])
    want = ("mouth_round",) if rnd > .5 and o > .12 else ("mouth_open",) if o > .42 else ("mouth_small", "mouth_open") if o > .12 else ("mouth_closed",)
    show(next((m for m in (*want, "mouth_closed") if m in pics), "mouth_closed"), head)
    return lambda: limb(near, "near_arm", "near_forearm", "sho", "elb", "hand")
