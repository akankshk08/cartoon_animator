"""3D set pieces for the cave, the ruins, the snowfield and the school yard."""
from __future__ import annotations
import math
import numpy as np
from .mesh3d import grid_faces, new_mesh, sphere, tube

KINDS = ("cavewall", "stalagmite", "stalactite", "crystal", "arch", "column", "brokenwall", "block", "peak", "pine", "drift", "schoolhouse", "flagpole", "bench")


def cone(scene, mat, base, top, r0, r1, n=18, rows=9, lump=0.0, seed=0):
    rng = np.random.default_rng(seed)
    t = np.linspace(0, 1, rows)
    p = np.array(base)[None] * (1 - t)[:, None] + np.array(top)[None] * t[:, None]
    r = r0 * (1 - t) ** 1.5 + r1
    v = tube(p, r, n, up=(1, 0, 0))
    if lump:
        v = v + rng.normal(size=v.shape) * lump * np.repeat(r, n)[:, None]
    return new_mesh("cone", v, grid_faces(rows, n), mat, scene)


def slab(scene, mat, corners, y0, y1):
    """A flat outline (x, z) given thickness from y0 to y1."""
    n = len(corners)
    v = [(x, y, z) for y in (y0, y1) for x, z in corners]
    f = [tuple(range(n)), tuple(range(2 * n - 1, n - 1, -1))] + [(k, n + k, n + (k + 1) % n, (k + 1) % n) for k in range(n)]
    return new_mesh("slab", v, f, mat, scene, smooth=False)


def piece(scene, st, p, r, data, box, cached):
    x, y, s, kind = p["x"], p["y"], p["s"], p["kind"]
    rockm = lambda: cached("cave", "#6E6685", rough=.95, noise=.35, noise_scale=1.4, bump=.9)
    marble = lambda: cached("marble", "#E4DAC0", rough=.8, noise=.18, noise_scale=2.5, bump=.5)
    if kind == "cavewall":
        N, M = 200, 90
        a, b = np.meshgrid(np.linspace(-20, 20, N), np.linspace(0, 1, M))
        # one curved sheet: up the far wall, then over the actors as a ceiling
        ang = b * math.pi * .80
        rng = np.random.default_rng(5)
        ph = rng.uniform(0, 6, (6, 2))
        rough = sum(np.sin(a * (.5 + .45 * k) + q[0]) * np.sin(b * (4 + 3 * k) + q[1]) / (1 + k) for k, q in enumerate(ph))
        Y = y - 6.5 + np.sin(ang + math.pi / 2) * 0 + 7.5 * np.cos(ang) + rough * .35
        Z = 6.6 * np.sin(ang) ** .8 + rough * .30 - .2
        hole = np.hypot((a + 3.4) / 2.4, (Z - 3.7) / 1.6) < 1
        f = [q for q in grid_faces(M, N, False) if not all(hole.ravel()[k] and Y.ravel()[k] > y - 3 for k in q)]
        r = np.hypot((a + 3.4) / 2.4, (Z - 3.7) / 1.6)            # points inside the opening move out to its edge, or the squares of the mesh show
        out = np.where(hole & (Y > y - 3), 1 / np.maximum(r, .05), 1)
        a, Z = -3.4 + (a + 3.4) * out, 3.7 + (Z - 3.7) * out
        o = new_mesh("cavewall", np.c_[a.ravel(), Y.ravel(), Z.ravel()], f, rockm(), scene)
        o.visible_shadow = False                                   # the key light still reaches the actors
    elif kind == "stalagmite":
        cone(scene, rockm(), (x, y, -.05), (x, y, s), s * .20, .02, lump=.06, seed=p["seed"])
    elif kind == "stalactite":
        o = cone(scene, rockm(), (x, y, p["z"] + .8), (x, y, p["z"] + .3 - s), s * .20, .02, lump=.06, seed=p["seed"])
        o.visible_shadow = False
    elif kind == "crystal":
        h = ("#6FD8E8", "#B48CF2", "#7DE0B0")[p["seed"] % 3]
        m = cached("cr" + h, h, rough=.08, coat=1, emit=1.6)
        for a, b, L in ((-.55, .1, .70), (.50, -.1, .78), (0, 0, 1.0), (.1, .45, .6)):
            d = np.array([math.sin(a), math.sin(b), 1.0])
            d /= np.linalg.norm(d)
            q = [np.array([x, y, -.05]) + d * s * L * t for t in (0, .001, .74, 1)]
            new_mesh("crystal", tube(q, np.array([.01, .10, .13, .004]) * s, 6, up=(1, 0, 0)), grid_faces(4, 6), m, scene, smooth=False)
    elif kind == "column":
        b = min(.40, s * .11)
        box(scene, marble(), (x, y, .13), (b * 1.45, b * 1.45, .13))
        n, rows = 40, 12
        z = np.linspace(.2, s, rows)
        a = np.linspace(0, 2 * math.pi, n, endpoint=False)
        flute = 1 - .07 * np.abs(np.sin(a * 8))
        v = np.array([(x + math.cos(t) * b * k, y + math.sin(t) * b * k, q + (.16 * math.sin(t * 2 + p["seed"]) + .08 * math.sin(t * 5) if j == rows - 1 else 0)) for j, q in enumerate(z) for t, k in zip(a, flute)] + [(x, y, s - .02)])
        new_mesh("column", v, grid_faces(rows, n) + [((rows - 1) * n + k, (rows - 1) * n + (k + 1) % n, rows * n) for k in range(n)], marble(), scene)
    elif kind == "arch":
        a = np.linspace(0, math.pi, 17)
        out = [(x - 2, 0), *[(x - math.cos(v) * 2.0, 2.6 + math.sin(v) * 2.1) for v in a], (x + 2, 0)]
        inn = [(x - 1.25, 0), *[(x - math.cos(v) * 1.25, 2.6 + math.sin(v) * 1.3) for v in a], (x + 1.25, 0)]
        for k in range(len(out) - 1):                               # one block per stone, with thin gaps
            c = np.array([out[k], out[k + 1], inn[k + 1], inn[k]])
            slab(scene, marble(), c.mean(axis=0) + (c - c.mean(axis=0)) * .985, y - .4, y + .4)
        ivy = cached("ivy", "#6E9A4C", rough=.7)
        for u in (-1.9, -1.5, 1.45, 1.8):
            for k in range(5):
                o = sphere("ivy", ivy, scene, 8, 10)
                o.location, o.scale = (x + u + .08 * math.sin(k * 2.1), y - .43, 3.5 - k * .28 - .3 * abs(math.sin(u * 5))), (.16, .05, .17)
    elif kind == "brokenwall":
        q = np.random.default_rng(p["seed"])
        n = p["n"]
        for j in range(n):
            h = max(1, round(s * q.uniform(.45, 1.0) / .45))
            for k in range(h):
                box(scene, marble(), (x + (j - n / 2 + .5 + .5 * (k % 2)) * .9, y, .22 + k * .45), (.44, .26, .217))
    elif kind == "block":
        o = box(scene, marble(), (x, y, s * .45), (s, s * .7, s * .48))
        o.rotation_euler = (0, r.uniform(-.12, .12), r.uniform(-.6, .6))
    elif kind == "peak":
        N = 26
        X, Y = np.meshgrid(np.linspace(-1, 1, N), np.linspace(-1, 1, N))
        q = np.random.default_rng(p["seed"])
        a, b = q.uniform(0, 6, 2)
        Z = np.maximum(0, 1 - np.hypot(X, Y)) * (1 + .25 * np.sin(X * 9 + a) * np.cos(Y * 8 + b)) + .05 * q.normal(size=X.shape)
        o = new_mesh("peak", np.c_[X.ravel() * s * 1.5, Y.ravel() * s, Z.ravel() * s], grid_faces(N, N, False), cached("peak", "#A9BCDB", rough=1), scene, smooth=False)
        o.location = (x, y, -.3)
        keep = [f for f in grid_faces(N, N, False) if Z.ravel()[list(f)].mean() > .55]
        if keep:
            c = new_mesh("snowcap", np.c_[X.ravel() * s * 1.5, Y.ravel() * s, Z.ravel() * s + s * .012], keep, cached("snow", "#FFFFFF", rough=.9), scene, smooth=False)
            c.location = (x, y, -.3)
    elif kind == "pine":
        new_mesh("trunk", tube([(x, y, z) for z in np.linspace(-.05, s * .3, 4)], np.full(4, s * .035), 12), grid_faces(4, 12), cached("pinebark", "#6B4A36"), scene)
        n, rows = 32, 6
        for z0, b, h in ((.14, .30, .42), (.36, .24, .42), (.58, .17, .42)):
            for off, colour, k0 in ((0, "#3F7A66", 0.0), (.012, "#FFFFFF", .38)):
                t = np.linspace(k0, 1, rows)
                a = np.linspace(0, 2 * math.pi, n, endpoint=False)
                lobe = 1 + .09 * np.sin(a * 8 + z0 * 9)
                v = np.array([(x + math.cos(q) * s * b * (1 - u) * k * 1.02, y + math.sin(q) * s * b * (1 - u) * k * 1.02, s * (z0 + h * u ** .85 + off)) for u in t for q, k in zip(a, lobe)])
                new_mesh("needles", v, grid_faces(rows, n), cached("pine" + colour, colour, rough=.85, bump=.8, noise_scale=10), scene)
    elif kind == "drift":
        o = sphere("drift", cached("snow", "#FFFFFF", rough=.9), scene)
        o.location, o.scale = (x, y, -.02), (s * 1.6, s * .8, s * .28)
    elif kind == "schoolhouse":
        wall, roof, trim = cached("swall", "#E9B872", rough=.9), cached("sroof", "#B5523F", rough=.8), cached("strim", "#FFF6E6")
        box(scene, wall, (x, y + 2.2, 1.7), (5.6, 2.2, 1.7))
        box(scene, cached("stower", "#F0C98A", rough=.9), (x, y + 1.4, 2.3), (1.5, 1.7, 2.3))
        slab(scene, roof, [(x - 1.9, 4.6), (x + 1.9, 4.6), (x, 6.0)], y - .5, y + 3.2)
        for u in (-3.75, 3.75):
            box(scene, roof, (x + u, y + 2.2, 3.55), (2.25, 2.5, .18))
        box(scene, cached("sdoor", "#6E4A8A"), (x, y - .33, .95), (.65, .05, .95))
        o = sphere("clock", trim, scene)
        o.location, o.scale = (x, y - .32, 3.5), (.48, .05, .48)
        for a, L in ((0, .34), (1.9, .24)):
            box(scene, cached("shand", "#3A3040"), (x + math.sin(a) * L / 2, y - .39, 3.5 + math.cos(a) * L / 2), (.025 + abs(math.sin(a)) * L / 2, .01, .025 + abs(math.cos(a)) * L / 2))
        lit = data.time in ("sunset", "night")
        for u in (-4.8, -3.6, -2.4, 2.4, 3.6, 4.8):
            box(scene, trim, (x + u, y - .02, 1.8), (.45, .04, .77))
            box(scene, cached("slit", "#FFD98A", emit=3) if lit else cached("sglass", "#7FB4CC", rough=.1), (x + u, y - .05, 1.8), (.38, .03, .70))
            box(scene, trim, (x + u, y - .08, 1.8), (.38, .02, .025))
            box(scene, trim, (x + u, y - .08, 1.8), (.025, .02, .70))
    elif kind == "flagpole":
        new_mesh("pole", tube([(x, y, z) for z in np.linspace(0, s, 4)], np.full(4, .04), 10), grid_faces(4, 10), cached("pole", "#8A92A6", metal=.7, rough=.35), scene)
        q = np.linspace(0, 1.4, 14)
        flag = new_mesh("flag", np.zeros((28, 3)), grid_faces(2, 14, False), cached("flag", "#E8744A", rough=.9), scene)

        def wave(t, bake, i):
            from .mesh3d import set_verts
            dy = .14 * np.sin(t * 4 + q * 4.5) * q
            set_verts(flag, np.concatenate([np.c_[x + q, y + dy, np.full(14, z)] for z in (s, s - .8)]))
        st.moving.append(wave)
    elif kind == "bench":
        wood = cached("bench", "#B07A4A", noise=.3, noise_scale=4)
        for z, d in ((.48, 0), (.85, .22)):
            box(scene, wood, (x, y + d, z), (1.0, .20 if d == 0 else .03, .05 if d == 0 else .14))
        for u in (-.75, .75):
            box(scene, cached("bleg", "#5B4636"), (x + u, y + .1, .24), (.05, .16, .24))
