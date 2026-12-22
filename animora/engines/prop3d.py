"""3D objects. Each is modelled in units of its radius, resting on z = -height, and moved as one rigid body."""
from __future__ import annotations
import math
import numpy as np
from .mesh3d import grid_faces, material, new_mesh, place, set_verts, sphere, tube
from .physics import TALL


class Prop3D:
    def __init__(self, p, scene):
        self.p, self.scene = p, scene
        self.parts: list = []                              # (object, offset, scale)
        self.h = TALL.get(p.kind, 1.0)
        getattr(self, "_" + p.kind)(lambda *a, **k: material("prop", *a, **k), p.colour)

    def add(self, o, off=(0, 0, 0), scale=(1, 1, 1)):
        self.parts.append((o, np.array(off, float), np.array(scale, float)))
        return o

    def ball_(self, m, off=(0, 0, 0), scale=(1, 1, 1), rows=20, cols=28):
        return self.add(sphere("part", m, self.scene, rows, cols), off, scale)

    def tube_(self, m, pts, r, up=(.13, .31, .94)):
        n = len(pts)
        return self.add(new_mesh("part", tube(np.array(pts, float), np.array(r, float), 24, up=up), grid_faces(n, 24), m, self.scene))

    def box_(self, m, off, half, bevel=.05):
        x, y, z = half
        c = [(a * x, b * y, q * z) for q in (-1, 1) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        o = new_mesh("part", c, [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], m, self.scene, smooth=False)
        b = o.modifiers.new("b", "BEVEL")
        b.width, b.segments = bevel, 3
        return self.add(o, off)

    def _mango(self, m, c):
        o = self.ball_(m(c, rough=.28, coat=.45, sub=.10, noise=1, noise_scale=1.1, colour2="#E4572E"), rows=24, cols=32)
        v = np.array([q.co[:] for q in o.data.vertices])
        v *= (1.0 + .06 * v[:, :1]) * np.array([1.04, .86, .92])
        set_verts(o, v)
        self.ball_(m("#6B4226"), (0, 0, .95), (.07, .07, .20), 8, 10)
        self.ball_(m("#5FB04A", rough=.4), (.36, 0, 1.12), (.40, .20, .05))

    def _apple(self, m, c):
        o = self.ball_(m(c, rough=.22, coat=.6, noise=.25, noise_scale=2), rows=24, cols=32)
        v = np.array([q.co[:] for q in o.data.vertices])
        q = np.hypot(v[:, 0], v[:, 1])
        v[:, 2] -= np.sign(v[:, 2]) * .30 * np.exp(-(q / .28) ** 2)
        set_verts(o, v * (1, 1, .93))
        self.ball_(m("#6B4226"), (0, 0, .85), (.05, .05, .26), 8, 10)
        self.ball_(m("#5FB04A", rough=.4), (.26, 0, 1.02), (.28, .14, .04))

    def _ball(self, m, c):
        self.ball_(m(c, rough=.3, coat=.5))
        self.tube_(m("#FFFFFF", rough=.4), [(math.cos(a) * .985, math.sin(a) * .985, 0) for a in np.linspace(0, 2 * math.pi, 41)], np.full(41, .06), up=(0, 0, 1))

    def _lantern(self, m, c):
        self.ball_(m(c, rough=.3, emit=3), scale=(.72, .72, .80))
        self.tube_(m("#3C4257", metal=.6), [(0, 0, -.98), (0, 0, -.97), (0, 0, -.72), (0, 0, -.71)], [.02, .66, .66, .02])
        self.tube_(m("#3C4257", metal=.6), [(0, 0, .72), (0, 0, .73), (0, 0, .92), (0, 0, 1.0)], [.02, .60, .36, .02])

    def _box(self, m, c):
        wood = m(c, rough=.75, noise=.3, noise_scale=3, bump=.3)
        self.box_(wood, (0, 0, 0), (.95, .95, .95))
        trim = m(shade(c, .74), rough=.8)
        for z in (-.84, .84):
            self.box_(trim, (0, 0, z), (1, 1, .14), .03)
        for x in (-.86, .86):
            for y in (-.86, .86):
                self.box_(trim, (x, y, 0), (.14, .14, .72), .03)

    def _book(self, m, c):
        self.box_(m(c, rough=.5), (0, 0, 0), (1, .74, .26), .04)
        self.box_(m("#FBF3DF", rough=.9), (.05, 0, 0), (1.0, .70, .20), .01)

    def _rock(self, m, c):
        o = self.ball_(m(c, rough=.95, noise=.3, noise_scale=1.6, bump=.8), rows=22, cols=30)
        v = np.array([q.co[:] for q in o.data.vertices])
        d = np.random.default_rng(3).normal(size=(14, 3))
        d /= np.linalg.norm(d, axis=1, keepdims=True)
        v *= np.minimum(1.0, .90 / np.maximum(.2, (v @ d.T).max(axis=1)))[:, None]        # flat facets
        set_verts(o, v)

    def _log(self, m, c):
        bark = m(c, rough=.95, noise=.35, noise_scale=5, bump=.9)
        self.tube_(bark, [(0, y, 0) for y in np.linspace(-2.2, 2.2, 12)], [1, *[1 - .03 * (k % 3) for k in range(10)], 1], up=(0, 0, 1))
        for s in (-1, 1):
            self.ball_(m("#E3C08E", rough=.9), (0, s * 2.2, 0), (.94, .03, .94))
            self.ball_(m("#C79A62", rough=.9), (0, s * 2.225, 0), (.50, .03, .50))

    def _barrel(self, m, c):
        z = np.linspace(-self.h, self.h, 13)
        self.tube_(m(c, rough=.75, noise=.3, noise_scale=4, bump=.4), [(0, 0, q) for q in z], [.02, *(.80 + .20 * np.cos(z[1:-1] / self.h * 1.35)), .02])
        for q in (-.72, -.30, .30, .72):
            a = np.linspace(0, 2 * math.pi, 33)
            r = .82 + .20 * math.cos(q * 1.35)
            self.tube_(m("#5B6070", metal=.8, rough=.4), [(math.cos(t) * r, math.sin(t) * r, q * self.h) for t in a], np.full(33, .055), up=(0, 0, 1))

    def _chest(self, m, c):
        wood, brass = m(c, rough=.7, noise=.3, noise_scale=4, bump=.35), m("#D9A73A", metal=.9, rough=.3)
        self.box_(wood, (0, 0, -.22), (1, .68, .52), .05)
        self.tube_(wood, [(x, 0, .28) for x in (-1, -.99, .99, 1)], [.02, .66, .66, .02], up=(0, 0, 1))
        for x in (-.70, .70):
            self.box_(brass, (x, 0, -.22), (.08, .71, .55), .02)
        self.box_(brass, (0, -.70, .22), (.16, .05, .18), .02)

    def _egg(self, m, c):
        o = self.ball_(m(c, rough=.35, coat=.3, noise=.25, noise_scale=3), scale=(.80, .80, 1.0))
        v = np.array([q.co[:] for q in o.data.vertices])
        set_verts(o, v * np.c_[1 - .14 * v[:, 2], 1 - .14 * v[:, 2], np.ones(len(v))])

    def _scroll(self, m, c):
        self.tube_(m(c, rough=.9), [(x, 0, 0) for x in (-1, -.99, .99, 1)], [.02, .22, .22, .02], up=(0, 0, 1))
        for x in (-1.08, 1.08):
            self.ball_(m("#8A5A34", rough=.5), (x, 0, 0), (.12, .17, .17))
        self.tube_(m("#C8433A"), [(x, 0, 0) for x in (-.09, -.08, .08, .09)], [.02, .25, .25, .02], up=(0, 0, 1))

    def _stick(self, m, c):
        self.tube_(m(c, rough=.95, noise=.3, noise_scale=6, bump=.6), [(-1, 0, 0), (-.5, .04, .03), (0, 0, 0), (.5, .05, .02), (1, 0, .05)], [.08, .13, .12, .11, .05])
        self.tube_(m(c, rough=.95), [(.35, .03, .02), (.52, .20, .10), (.62, .34, .16)], [.07, .06, .02])

    def _gem(self, m, c):
        a = np.linspace(0, 2 * math.pi, 8, endpoint=False)
        ring = lambda r, z: [(math.cos(q) * r, math.sin(q) * r, z) for q in a]
        v = [(0, 0, -1), *ring(.86, .20), *ring(.52, .66), (0, 0, .66)]
        f = [(0, 1 + (k + 1) % 8, 1 + k) for k in range(8)] + [(1 + k, 1 + (k + 1) % 8, 9 + (k + 1) % 8, 9 + k) for k in range(8)] + [(9 + k, 9 + (k + 1) % 8, 17) for k in range(8)]
        self.add(new_mesh("gem", v, f, m(c, rough=.05, coat=1, emit=.35), self.scene, smooth=False))

    def pose(self, t, i):
        from mathutils import Matrix, Vector
        r, a, ax = self.p.size, float(t["roll"][i]), float(t["axis"][i])
        r *= max(1e-3, 1 - float(t["gone"][i])) if "gone" in t else 1
        axis = Vector((-math.sin(ax), math.cos(ax), 0))
        # a log or barrel lies across its rolling direction
        m = np.array(Matrix.Rotation(a, 3, axis)) @ (np.array(Matrix.Rotation(ax, 3, "Z")) if self.p.kind == "log" else np.eye(3))
        pos = t["pos"][i]
        for o, off, sc in self.parts:
            place(o, m, pos + m @ (off * r), sc * r)


def shade(h, k):
    return "#%02X%02X%02X" % tuple(int(int(h[q:q + 2], 16) * k) for q in (1, 3, 5))
