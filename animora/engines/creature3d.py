"""3D bodies for every rig, built from the shared shapes in anatomy.py: skinned tubes, painted coats, jaws and wings."""
from __future__ import annotations
import math
import numpy as np
from . import anatomy as A
from .actor3d import RING, Actor3D
from .anatomy_head import EYES, colours, head_parts
from .mesh3d import basis, capped, ends, grid_faces, lin, material, new_mesh, place, set_verts, sphere, tube
from .skeleton import Dims

SCALY = ("snake", "dinosaur", "dragon", "crocodile", "frog")
# painted part -> which side of the tube it covers: from this height downward (1 = the whole ring)
UNDER = {"belly": .10, "throat": -.05, "cheeks": -.02}


def ring_verts(p: A.Part, n: int) -> np.ndarray:
    t, a, b = A.frames(p.path, p.up)
    q = np.linspace(0, 2 * math.pi, n, endpoint=False)
    c, s = np.cos(q)[None, :, None], np.sin(q)[None, :, None]
    return (p.path[:, None] + a[:, None] * c * p.r[:, None, :1] + b[:, None] * s * p.r[:, None, 1:]).reshape(-1, 3)


def two_tone(name, c1, c2, **skin):
    """One skin with a second colour where the painted vertex mask is positive."""
    m = material(name, c1, **skin)
    nt = m.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    at, gt, mx = (nt.nodes.new(k) for k in ("ShaderNodeAttribute", "ShaderNodeMapRange", "ShaderNodeMix"))
    at.attribute_name = "paint"
    gt.inputs["From Min"].default_value, gt.inputs["From Max"].default_value = -.05, .05
    mx.data_type = "RGBA"
    a, b = (q for q in mx.inputs if q.type == "RGBA" and q.name in "AB")
    a.default_value, b.default_value = (*lin(c1), 1), (*lin(c2), 1)
    nt.links.new(at.outputs["Fac"], gt.inputs["Value"])
    nt.links.new(gt.outputs[0], mx.inputs[0])
    nt.links.new(next(q for q in mx.outputs if q.type == "RGBA"), bsdf.inputs["Base Color"])
    return m


class Creature3D(Actor3D):
    def __init__(self, ch, scene):
        a, pal = ch.appearance, ch.appearance.palette
        self.ch, self.a, self.d, self.scene, self.pal = ch, a, Dims(ch), scene, colours(ch)
        scaly = a.rig in SCALY or a.species in SCALY
        self.skin = dict(rough=.42, coat=.18, sub=.04, bump=.35, noise_scale=34) if scaly else dict(rough=.60, sub=.10, bump=.05, noise_scale=30) if a.rig == "human" else dict(rough=.74, sheen=.40, sub=.05, bump=.24, noise_scale=20)
        self.mats: dict = {}
        self.fur = self.mat("fur")
        self.white = material("eye", "#FBFBF7" if a.snout != "serpent" else "#FFF2B8", rough=.12, coat=.6)
        self.iris = material("iris", pal.iris, rough=.2, coat=.8)
        self.black = material("pupil", "#0B0810", rough=.08, coat=1)
        self.shine = material("shine", "#FFFFFF", emit=2.2)
        self.brow_m = material("brow", self.pal["pattern"] if a.hair != "none" else blend_hex(pal.fur, "#1A1026", .70), rough=.8)
        self.objs: list | None = None
        N = lambda name, mats, rows: new_mesh(name, np.zeros((rows * RING, 3)), grid_faces(rows, RING), mats, scene)
        self._build_eyes(scene, N)
        if a.snout in ("button", "short", "pig", "human"):
            k = self.mk = 17
            self.mouth = new_mesh("mouth", np.zeros((6 * k, 3)), grid_faces(6, k, False), self.mat("mouth"), scene)
            self.teeth = new_mesh("teeth", np.zeros((3 * k, 3)), grid_faces(3, k, False), self.mat("teeth"), scene)
            self.tongue = sphere("tongue", self.mat("tongue"), scene, 12, 16)
            self.lip = N("lip", self.brow_m, k)
        if a.glasses:
            self.specs = [N("specs", self.black, 25) for _ in range(2)]

    def mat(self, role):
        if role not in self.mats:
            c = self.pal.get(role, role)
            how = {"nose": dict(rough=.18, coat=.7), "nose_light": dict(rough=.35, coat=.3), "teeth": dict(rough=.2, coat=.4), "mouth": dict(rough=.5), "tongue": dict(rough=.3, coat=.3, sub=.1), "horn": dict(rough=.35, coat=.3), "hoof": dict(rough=.4, coat=.2),
                   "cloth": dict(rough=.88, sheen=.5, bump=.45, noise_scale=60), "cloth2": dict(rough=.9, bump=.4, noise_scale=70), "shoe": dict(rough=.4, coat=.25), "leg": dict(rough=.5), "whisker": dict(rough=.4), "accent": dict(rough=.5, sub=.1)}.get(role, self.skin)
            self.mats[role] = material(role, c, **how)
        return self.mats[role]

    def _build(self, parts):
        self.objs = []
        painted = {p.on: p for p in parts if isinstance(p, A.Part) and p.on and not p.name.startswith("inner")}
        for p in parts:
            if isinstance(p, A.Mark):
                n = len(p.path)
                self.objs.append(new_mesh("mark", np.zeros((3 * n, 3)), grid_faces(3, n, False), self.mat(p.colour), self.scene))
            elif isinstance(p, (A.Sheet, A.Patch)):
                r, c = p.pts.shape[:2]
                o = new_mesh(p.name, p.pts.reshape(-1, 3), grid_faces(r, c, False), self.mat(p.colour), self.scene, subdiv=1)
                s = o.modifiers.new("t", "SOLIDIFY")
                s.thickness, s.offset = self.d.limb * (.18 if isinstance(p, A.Sheet) else .35), 0
                self.objs.append(o)
            elif p.on and not p.name.startswith("inner"):
                self.objs.append(None)
            else:
                rows = len(p.path)
                q = painted.get(p.name)
                m = two_tone(p.name, self.pal.get(p.colour, p.colour), self.pal[q.colour], **self.skin) if q else self.mat(p.colour)
                o = new_mesh(p.name, ring_verts(p, RING), grid_faces(rows, RING) + ends(rows, RING), m, self.scene, subdiv=1 if max(p.r.max(), 0) > self.d.limb * .55 else 0)
                if q:
                    o.data.attributes.new("paint", "FLOAT", "POINT").data.foreach_set("value", self._mask(p, q).ravel().astype(np.float32))
                self.objs.append(o)

    def _mask(self, p, q) -> np.ndarray:
        """Where the second colour lies: along the part of the tube the painted shape covers, on its underside."""
        near = lambda x: int(np.argmin(np.linalg.norm(p.path - x, axis=1)))
        u = np.arange(len(p.path))[:, None].astype(float)
        lo, hi = sorted((near(q.path[0]), near(q.path[-1])))
        ends = np.minimum(u - lo, hi - u) / 1.5 + .4
        if q.name.startswith("sock"):
            return np.repeat((u - lo) / 2, RING, axis=1)
        h = np.sin(np.linspace(0, 2 * math.pi, RING, endpoint=False))[None, :]
        limit = UNDER.get(q.name, .1) if self.d.lean > .5 or self.d.family != "biped" else -.45
        side = limit - h
        if hi >= len(p.path) - 2:
            ends = (u - lo) / 1.5 + .4
        return np.minimum(side, ends) if q.name != "cheeks" else np.repeat(side, len(p.path), axis=0)

    def pose(self, act, i: int):
        parts = A.body_parts(self.ch, act, i)
        h, hp = head_parts(self.ch, act, i)
        parts = [p for p in [*parts, *hp]]
        if self.objs is None:
            self._build(parts)
        for p, o in zip(parts, self.objs, strict=True):
            if o is None:
                continue
            if isinstance(p, A.Mark):
                t = np.gradient(p.path, axis=0)
                t /= np.maximum(1e-9, np.linalg.norm(t, axis=1, keepdims=True))
                s = np.cross(p.normal, t) * p.width[:, None] * .5
                lift = p.normal * p.width[:, None] * .06
                set_verts(o, np.concatenate([p.path - s, p.path + lift, p.path + s]))
            elif isinstance(p, (A.Sheet, A.Patch)):
                set_verts(o, p.pts.reshape(-1, 3))
            else:
                v = ring_verts(p, RING)
                v[:, 2] = np.maximum(v[:, 2], .004)
                set_verts(o, v)
        self._face(h, act, i)

    def _face(self, h, act, i):
        a, R = self.a, h.R
        lon, lat, size, _ = (.52, .72, 1.05, 1.0) if a.species == "frog" else EYES[a.snout]
        yaw, pitch, roll = (float(v) for v in act.head[i])
        for e in self.eyes:
            s = e["s"]
            c, n, _ = h.eye(s)
            E = basis(yaw + s * lon * .62, pitch - (.06 if lat < .45 else .16), roll)
            up_by = .36 * size + .12
            self._pose_eye(e, c, E, R, h.get, lambda t, up: h.on(s * (lon + (t - .5) * .54 * size), lat + up_by + up, 1.05), size, a.snout in ("serpent", "jaw") or a.species in ("cat", "fox"))
        if h.muz:
            self._lips(h)
        if a.glasses:
            for o, s in zip(self.specs, (1, -1)):
                w = np.linspace(0, 2 * math.pi, 25)
                set_verts(o, tube([h.on(s * lon + .30 * math.cos(t), lat + .34 * math.sin(t), 1.22) for t in w], np.full(25, R * .025), RING))

    def _lips(self, h):
        k, R, op = self.mk, h.R, h.open
        y, top, low = h.lips(k)
        show = op > .035
        self.mouth.hide_render = not show
        if show:
            set_verts(self.mouth, np.concatenate([h.skin(y, top + (low - top) * r) for r in np.linspace(0, 1, 6)]))
        set_verts(self.lip, tube(h.skin(y, top, 1.03), capped(k) * R * .017, RING))
        th = h.get("m_teeth")
        self.teeth.hide_render = not (show and (th > .15 or op > .55))
        if not self.teeth.hide_render:
            q = min(.45, .25 + .3 * th)
            set_verts(self.teeth, np.concatenate([h.skin(y * .90, top + (low - top) * r * q, 1.045) for r in (0, .5, 1)]))
        self.tongue.hide_render = not (show and (h.get("m_tongue") > .2 or op > .5))
        if not self.tongue.hide_render:
            c = h.skin(np.zeros(1), low[k // 2:k // 2 + 1] + .10 * op, 1.0)[0]
            place(self.tongue, h.B, c, (R * .035, R * abs(y[0]) * .60, R * .12 * op))


def blend_hex(a, b, t):
    P, Q = ([int(h[k:k + 2], 16) for k in (1, 3, 5)] for h in (a, b))
    return "#%02X%02X%02X" % tuple(int(round(x + (y - x) * t)) for x, y in zip(P, Q))
