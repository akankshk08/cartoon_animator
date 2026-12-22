"""3D environments built from the same set pieces as the 2D backdrops, plus lighting and atmosphere."""
from __future__ import annotations
import math
import bpy
import numpy as np
from ..schemas import Scene
from .mesh3d import capped, grid_faces, lin, material, new_mesh, place, sphere, tube
from .places3d import KINDS as PLACES, piece as place_piece
from .sets import GROUND, TIMES, pieces

# sun elevation, azimuth, strength, colour, fill strength
SUN = {"morning": (32, -38, 3.6, "#FFE0B0", .75), "day": (55, -30, 4.2, "#FFF4DE", .95), "sunset": (13, 52, 3.6, "#FFB27A", .80), "night": (40, -40, .85, "#9FB8FF", .30)}


class Stage:
    def __init__(self):
        self.moving = []

    def animate(self, t, bake, i):
        for fn in self.moving:
            fn(t, bake, i)


def link_instance(o, scene, loc, scale, rz=0.0):
    q = bpy.data.objects.new(o.name, o.data)
    for m in o.modifiers:
        n = q.modifiers.new(m.name, m.type)
        if m.type == "SUBSURF":
            n.levels = n.render_levels = m.render_levels
    scene.collection.objects.link(q)
    q.location, q.rotation_euler = loc, (0, 0, rz)
    q.scale = (scale,) * 3 if np.isscalar(scale) else scale
    return q


def canopy(name, mat, scene, rng):
    """A clumpy leaf ball: a sphere pushed out into soft lobes."""
    o = sphere(name, mat, scene, 34, 44)
    v = np.array([p.co[:] for p in o.data.vertices])
    c = rng.normal(size=(26, 3))
    c /= np.linalg.norm(c, axis=1, keepdims=True)
    near = (v @ c.T).max(axis=1)
    v *= (.80 + .30 * np.clip((near - .78) / .22, 0, 1) ** .6)[:, None]
    o.data.vertices.foreach_set("co", v.astype(np.float32).ravel())
    return o


def hidden(o):
    o.hide_render = True
    return o


def grass_blades(scene, mat, rng, n, area, avoid, tall=1.0):
    """One mesh holding many curved blades: cheap to trace and needs no particle system."""
    x, y = rng.uniform(area[0], area[1], n), rng.uniform(area[2], area[3], n)
    keep = ~avoid(x, y)
    x, y = x[keep], y[keep]
    n = len(x)
    h = rng.uniform(.045, .13, n) * (1 + .6 * (y > 1.4)) * tall
    a = rng.uniform(0, 2 * math.pi, n)
    lean = rng.uniform(.1, .5, n) * h
    w = .010 + .006 * rng.random(n)
    dx, dy = np.cos(a), np.sin(a)
    v = np.stack([np.c_[x - dy * w, y + dx * w, 0 * x], np.c_[x + dy * w, y - dx * w, 0 * x], np.c_[x + dx * lean * .4 - dy * w * .6, y + dy * lean * .4 + dx * w * .6, h * .6],
                  np.c_[x + dx * lean * .4 + dy * w * .6, y + dy * lean * .4 - dx * w * .6, h * .6], np.c_[x + dx * lean, y + dy * lean, h]], axis=1).reshape(-1, 3)
    f = []
    for k in range(n):
        q = k * 5
        f += [(q, q + 1, q + 3, q + 2), (q + 2, q + 3, q + 4)]
    return new_mesh("grass", v, f, mat, scene)


def build_set(scene, data: Scene, mode: str) -> Stage:
    st = Stage()
    cin = mode == "cinematic"
    top, bot, near, far, sun, shade, _ = TIMES[data.time]
    rng = np.random.default_rng(7)
    loc = data.location
    nature = loc in ("meadow", "pond", "forest")
    leafy = nature or loc in ("ruins", "school")
    g = GROUND[loc] or ("#6DAE48", "#8CC65A")
    if nature and data.time == "sunset":
        g = ("#6F8F3E", "#A08A45")
    lights(scene, data, mode)
    if cin:
        air(scene, data)
    # ground, gently rolling away from the acting area
    N = 90
    xs, ys = np.linspace(-60, 60, N), np.linspace(-14, 80, N)
    X, Y = np.meshgrid(xs, ys)
    away = np.clip((np.hypot(X * .8, Y) - 9) / 30, 0, 1)
    Z = away * (np.sin(X * .13 + 1) * 1.1 + np.sin(Y * .11 + X * .05) * 1.3 + .9) if nature else X * 0
    if loc == "pond":
        q = np.hypot((X - 3.6) / 5.4, (Y - 7.2) / 3.5)
        Z = Z - .9 * np.clip(1.15 - q, 0, 1)
    new_mesh("ground", np.c_[X.ravel(), Y.ravel(), Z.ravel()], grid_faces(N, N, False), material("ground", g[1], rough=.95, noise=1, noise_scale=.35 if nature else 1.2, colour2=g[0], bump=.25), scene)
    avoid = (lambda x, y: np.hypot((x - 3.6) / 5.0, (y - 7.2) / 3.2) < 1) if loc == "pond" else (lambda x, y: x > 1e9)
    if nature:
        blade = material("blade", g[1], rough=.6, sub=.0, noise=1, noise_scale=.5, colour2=g[0])
        grass_blades(scene, blade, rng, 42000, (-9, 11, -2.2, 9), avoid)
        grass_blades(scene, blade, rng, 26000, (-9, 11, -7.5, -2.2), avoid, .55)        # short in front, so it never stands before the lens
    elif loc == "ruins":
        grass_blades(scene, material("blade", "#7E9450", rough=.6), rng, 9000, (-9, 11, -2.2, 9), lambda x, y: np.sin(x * 1.7) + np.sin(y * 2.3 + x) < .35)
    if leafy:
        bark = material("bark", "#7A5238", rough=.95, noise=.35, noise_scale=6, bump=.8)
        leafc = ("#5DA648", "#74B650", "#4B9250") if data.time != "sunset" else ("#8E9440", "#B5873A", "#6E8842")
        balls = [hidden(canopy("canopy", material("leaf", c, rough=.7, sheen=.2, noise=.35, noise_scale=5, bump=.9), scene, rng)) for c in leafc]
    rockm = material("rock", "#8E94A2", rough=.9, noise=.3, noise_scale=2, bump=.6)
    for k, p in enumerate(pieces(data)):
        r = np.random.default_rng(p["seed"])
        x, y, s, kind = p["x"], p["y"], p["s"], p["kind"]
        if kind == "tree":
            pts = np.array([(x + .06 * s * math.sin(t * 2.2 + p["seed"]), y, t * s * .58 - .1) for t in np.linspace(0, 1, 10)])
            new_mesh("trunk", tube(pts, s * np.linspace(.062, .040, 10), 16), grid_faces(10, 16), bark, scene)
            group = []
            for ox, oy, oz, q in ((-.17, .03, .60, .20), (.18, -.02, .63, .19), (0, 0, .82, .25), (.03, .12, .66, .20), (-.05, -.11, .67, .17)):
                o = link_instance(balls[r.integers(3)], scene, (x + ox * s, y + oy * s, oz * s), (q * s, q * s, q * s * .84), r.uniform(0, 6))
                group.append((o, o.location.x))
            wind = {"windy": 1.0}.get(data.weather, .25)
            st.moving.append(lambda t, b, i, G=group, a=s * .012 * wind, ph=p["seed"] % 7: [setattr(o.location, "x", x0 + a * math.sin(t * 1.7 + ph)) for o, x0 in G])
        elif kind == "bush":
            for ox, q in ((-.45, .5), (.35, .55), (0, .7)):
                link_instance(balls[r.integers(3)], scene, (x + ox * s, y + r.uniform(-.1, .1), q * s * .55), (q * s, q * s, q * s * .8), r.uniform(0, 6))
        elif kind == "rock":
            o = canopy("rock", rockm, scene, r)
            o.location, o.scale = (x, y, s * .25), (s, s * .8, s * .75)
        elif kind == "hill":
            h = sphere("hill", material("hill", far if y < 45 else bot, rough=1), scene, 16, 40) if k < 1 else None
            if h is None:
                h = sphere("hill", material("hill", mixl(far, top if data.time == "sunset" else bot, min(.62, y / 85)), rough=1), scene, 16, 40)
            if loc == "snowfield":
                h.data.materials[0] = cached("snowhill", "#E9F1FA", rough=.95)
            h.location, h.scale = (x, y, -s * .1), (s * 2.6, s * 1.2, s * 1.15)
        elif kind == "flower":
            c = ("#FFFFFF", "#FFD94F", "#FF8FA8", "#B99CF2")[p["seed"] % 4]
            new_mesh("stem", tube([(x, y, z) for z in np.linspace(0, s * 1.1, 4)], np.full(4, .006), 6), grid_faces(4, 6), cached("fstem", "#4C9440"), scene)
            for a in range(6):
                o = sphere("petal", cached("p" + c, c), scene, 6, 8)
                o.location, o.scale = (x + math.cos(a * 1.047) * s * .18, y + math.sin(a * 1.047) * s * .12, s * 1.12 + math.sin(a * 1.047) * s * .12), (s * .13, s * .10, s * .11)
            o = sphere("eye", cached("feye", "#F2A93B"), scene, 6, 8)
            o.location, o.scale = (x, y - s * .06, s * 1.12), (s * .11,) * 3
        elif kind == "reed":
            m = cached("reed", "#6F8F3F")
            for j in (-1, 0, 1):
                tip = s * (1 - .12 * abs(j))
                new_mesh("reed", tube([(x + j * .08 * s * z * z, y + .04 * j, z * tip) for z in np.linspace(0, 1, 5)], np.linspace(.016, .008, 5), 6), grid_faces(5, 6), m, scene)
            o = sphere("cattail", cached("cat", "#6B4027"), scene, 10, 12)
            o.location, o.scale = (x, y, s * 1.02), (.032, .032, .11)
        elif kind == "water":
            w = material("water", "#2E7FA0" if data.time != "sunset" else "#5A6E9A", rough=.06, coat=.3, bump=.12, noise_scale=3)
            a = np.linspace(0, 2 * math.pi, 48, endpoint=False)
            v = [(3.6, 7.2, -.10)] + [(3.6 + 5.7 * math.cos(q), 7.2 + 3.7 * math.sin(q), -.10) for q in a]
            new_mesh("water", v, [(0, j + 1, (j + 1) % 48 + 1) for j in range(48)], w, scene, smooth=False)
        elif kind == "sea":
            new_mesh("sea", [(-90, 7.5, .03), (90, 7.5, .03), (90, 200, .03), (-90, 200, .03)], [(0, 1, 2, 3)], material("sea", "#2C8FB0", rough=.08, bump=.3, noise_scale=1.5), scene, smooth=False)
        elif kind == "fence":
            m = cached("fence", "#E3C296")
            for j in range(p["n"]):
                box(scene, m, (x + j * .75, y, .47), (.055, .025, .49))
            for z in (.35, .68):
                box(scene, m, (x + (p["n"] - 1) * .375, y + .03, z), ((p["n"] - 1) * .375 + .2, .018, .045))
        elif kind == "mushroom":
            o = sphere("stalk", cached("stalk", "#F4E6CF"), scene, 10, 14)
            o.location, o.scale = (x, y, s * .4), (s * .24, s * .24, s * .5)
            o = sphere("capm", cached("capm", "#D8503F"), scene, 14, 20)
            o.location, o.scale = (x, y, s * .85), (s * .75, s * .75, s * .42)
        elif kind == "cloud" and not cin:
            m = cached("cloud", "#FFFFFF", emit=.35)
            for j in range(4):
                o = sphere("puff", m, scene, 12, 18)
                q = s * (.20 + .14 * math.sin(math.pi * (j + .7) / 4))
                o.location, o.scale = (x * 1.6 + (j - 1.5) * s * .28, y + 20, p["z"] * 1.25), (q * 1.3, q, q)
        elif kind in PLACES:
            place_piece(scene, st, p, r, data, box, cached)
        elif kind not in ("tuft", "cloud"):
            built(scene, p, r, data)
    if data.weather in ("rain", "snow", "windy"):
        falling(scene, st, data.weather, rng)
    return st


_cache: dict = {}


def cached(key, colour, **kw):
    if key not in _cache:
        _cache[key] = material(key, colour, rough=kw.pop("rough", .65), **kw)
    return _cache[key]


def mixl(a, b, t):
    A, B = ([int(h[i:i + 2], 16) for i in (1, 3, 5)] for h in (a, b))
    return "#%02X%02X%02X" % tuple(int(x + (y - x) * t) for x, y in zip(A, B))


def box(scene, mat, loc, half):
    c = [(x * half[0], y * half[1], z * half[2]) for z in (-1, 1) for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    o = new_mesh("box", c, [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], mat, scene, smooth=False)
    o.location = loc
    b = o.modifiers.new("b", "BEVEL")
    b.width, b.segments = min(half) * .3, 2
    return o


def built(scene, p, r, data):
    """Street, room and beach furniture."""
    x, y, s, kind = p["x"], p["y"], p["s"], p["kind"]
    lit = data.time in ("sunset", "night")
    if kind == "house":
        c = ("#E8A87C", "#C38D9E", "#85B8A5", "#E8C07D", "#8FA8D0")[p["seed"] % 5]
        box(scene, cached("h" + c, c, rough=.9), (x, y + 1.5, s / 2), (s * .42, 1.5, s / 2))
        w = s * .46
        v = [(x - w, y - .15, s), (x + w, y - .15, s), (x, y - .15, s * 1.25), (x - w, y + 3.1, s), (x + w, y + 3.1, s), (x, y + 3.1, s * 1.25)]
        new_mesh("roof", v, [(0, 1, 2), (3, 5, 4), (0, 2, 5, 3), (1, 4, 5, 2), (0, 3, 4, 1)], cached("roof", "#A5524A"), scene, smooth=False)
        for a in range(3):
            for b in (-1, 0, 1):
                on = lit and (p["seed"] >> (a * 3 + b + 1)) % 3
                q = (x + b * s * .25, y - .01, s * (.82 - a * .28))
                box(scene, cached("frame", "#FFF4E0"), q, (s * .095, .03, s * .095))
                box(scene, cached("lit", "#FFD98A", emit=3) if on else cached("glass", "#4C5F86", rough=.1), (q[0], y - .03, q[2]), (s * .078, .03, s * .078))
    elif kind in ("lamp", "lampstand"):
        new_mesh("post", tube([(x, y, z) for z in np.linspace(0, s, 5)], np.full(5, .04), 10), grid_faces(5, 10), cached("post", "#3C4257", metal=.6), scene)
        o = sphere("bulb", cached("bulb", "#FFE7B0", emit=9 if lit or kind == "lampstand" else .3), scene)
        o.location, o.scale = (x, y, s), (.17, .17, .20)
    elif kind == "pavement":
        box(scene, cached("pave", "#C9C6C0", rough=.95), (0, 4.4, .05), (40, 1.7, .07))
    elif kind == "wall":
        box(scene, cached("wall", "#EFD8B2", rough=.95), (0, 4.4, 2.4), (14, .1, 2.6))
        box(scene, cached("skirt", "#FFF6E6"), (0, 4.28, .12), (14, .04, .12))
    elif kind == "window":
        box(scene, cached("pane", TIMES[data.time][1], emit=2.0), (x, 4.29, 1.75), (.85, .02, .72))
        for a in (((x, 4.25, 1.75), (.03, .03, .74)), ((x, 4.25, 1.75), (.87, .03, .03)), ((x, 4.25, 2.5), (.95, .05, .05)), ((x, 4.25, 1.0), (.95, .08, .05)), ((x - .9, 4.25, 1.75), (.05, .05, .8)), ((x + .9, 4.25, 1.75), (.05, .05, .8))):
            box(scene, cached("sash", "#FFF9EC"), *a)
    elif kind == "shelf":
        wood = cached("wood", "#9A623C", noise=.3, noise_scale=3)
        for z in (.05, .55, 1.05, 1.6):
            box(scene, wood, (x, 4.05, z), (.72, .17, .03))
        for q in (-.72, .72):
            box(scene, wood, (x + q, 4.05, .82), (.03, .17, .82))
        for z in (.08, .58, 1.08):
            q = x - .64
            while q < x + .5:
                w, h = r.uniform(.03, .06), r.uniform(.16, .22)
                c = ("#D85A4A", "#3F8FA8", "#E8B84A", "#6FA86A", "#8A6FB8")[r.integers(5)]
                box(scene, cached("bk" + c, c), (q + w, 4.02, z + h), (w * .92, .12, h))
                q += 2 * w
    elif kind == "sofa":
        m = cached("sofa", "#4F8F97", rough=.95, sheen=.5)
        for a in (((x, 3.35, .30), (1.15, .42, .22)), ((x, 3.72, .72), (1.15, .13, .42)), ((x - 1.2, 3.35, .42), (.14, .44, .36)), ((x + 1.2, 3.35, .42), (.14, .44, .36))):
            o = box(scene, m, *a)
            o.modifiers[0].width, o.modifiers[0].segments = .09, 5
    elif kind == "rug":
        o = sphere("rug", cached("rug", "#C9584F", rough=1, noise=.4, noise_scale=9), scene, 10, 48)
        o.location, o.scale = (x, y, 0), (s, s * .55, .014)
    elif kind == "palm":
        new_mesh("trunk", tube([(x + .16 * s * t * t, y, t * s * .85) for t in np.linspace(0, 1, 10)], s * np.linspace(.045, .028, 10), 12), grid_faces(10, 12), cached("palm", "#A9764A", noise=.4, noise_scale=8), scene)
        for a in np.linspace(0, 2 * math.pi, 8, endpoint=False):
            o = sphere("frond", cached("frond", "#4FA35A"), scene, 10, 14)
            o.location = (x + .16 * s + math.cos(a) * s * .2, y + math.sin(a) * s * .2, s * .86)
            o.scale, o.rotation_euler = (s * .23, s * .05, s * .02), (0, .35, a)


def lights(scene, data, mode):
    el, az, power, colour, fillk = SUN[data.time]
    if data.location == "cave":                                    # only a little daylight comes in
        power, colour, fillk = power * .60, "#BFD8F2", fillk * .85
    elif data.location == "snowfield":                              # snow reflects a lot of light by itself
        power, fillk = power * .75, fillk * .72
    cin = mode == "cinematic"
    top, bot = TIMES[data.time][:2]
    w = scene.world or bpy.data.worlds.new("w")
    scene.world = w
    if hasattr(w, "use_nodes"):
        w.use_nodes = True
    nt = w.node_tree
    nt.nodes.clear()
    out, bg = nt.nodes.new("ShaderNodeOutputWorld"), nt.nodes.new("ShaderNodeBackground")
    co, sep, ramp = nt.nodes.new("ShaderNodeTexCoord"), nt.nodes.new("ShaderNodeSeparateXYZ"), nt.nodes.new("ShaderNodeValToRGB")
    nt.links.new(co.outputs["Generated"], sep.inputs[0])
    nt.links.new(sep.outputs[2], ramp.inputs[0])
    nt.links.new(ramp.outputs[0], bg.inputs[0])
    nt.links.new(bg.outputs[0], out.inputs[0])
    e = ramp.color_ramp.elements
    e[0].position, e[0].color = 0.0, (*lin(bot), 1)
    e[1].position, e[1].color = .30, (*lin(top), 1)
    bg.inputs[1].default_value = fillk
    s = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
    s.data.energy, s.data.color, s.data.angle = power * (1.1 if cin else .9), lin(colour), math.radians(2 if cin else 5)
    s.rotation_euler = (math.radians(90 - el), 0, math.radians(az))
    scene.collection.objects.link(s)
    night = 1 if data.time != "night" else .45 if not cin else 1.7 if data.location == "cave" else .8      # cinematic nights are dark around the actors, not on their faces
    # back light separates characters from the background; soft key keeps faces readable
    for name, loc, size, power, c in (("rim", (-3.5, 4.0, 4.2), 3, 260 if cin else 130, colour if data.time != "day" else "#FFFFFF"), ("key", (2.5, -6.0, 3.8), 5, (120 if cin else 150) * night, "#FFF0DD" if data.time != "night" else "#A8BCFF")):
        o = bpy.data.objects.new(name, bpy.data.lights.new(name, "AREA"))
        o.data.energy, o.data.size, o.data.color = power, size, lin(c)
        o.location = loc
        d = np.array([0, 0, .8]) - np.array(loc)
        o.rotation_euler = (math.acos(-d[2] / np.linalg.norm(d)), 0, math.atan2(d[1], d[0]) - math.pi / 2 + math.pi * 0)
        o.visible_camera = False
        scene.collection.objects.link(o)
        LIGHTS.append((o, np.array(loc)))


LIGHTS: list = []
AIR = {"forest": .016, "cave": .020, "ruins": .010, "meadow": .006, "pond": .010, "snowfield": .005, "street": .007, "school": .005}


def air(scene, data):
    """Real scattering air for the cinematic mode: sunbeams between trees, haze in the distance, depth in the picture."""
    k = AIR.get(data.location)
    if not k:
        return
    k *= {"morning": 1.5, "day": .8, "sunset": 1.3, "night": 1.1}[data.time] * (1.6 if data.weather in ("rain", "snow") else 1)
    m = bpy.data.materials.new("air")
    if hasattr(m, "use_nodes"):
        m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out, vol = nt.nodes.new("ShaderNodeOutputMaterial"), nt.nodes.new("ShaderNodeVolumeScatter")
    vol.inputs["Density"].default_value, vol.inputs["Anisotropy"].default_value = k, .55
    vol.inputs["Color"].default_value = (*lin({"night": "#A9BEFF", "sunset": "#FFD9B0"}.get(data.time, "#F3F6FF")), 1)
    nt.links.new(vol.outputs[0], out.inputs["Volume"])
    v = [(x, y, z) for z in (-.4, 9) for x, y in ((-26, -16), (26, -16), (26, 34), (-26, 34))]
    new_mesh("air", v, [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], m, scene, smooth=False)


def falling(scene, st, kind, rng):
    n = {"rain": 260, "snow": 260, "windy": 34}[kind]
    m = cached(kind, {"rain": "#CFE4FF", "snow": "#FFFFFF", "windy": "#D9853B"}[kind], emit=.4 if kind != "windy" else 0)
    p0 = np.c_[rng.uniform(-6, 7, n), rng.uniform(.9 if kind == "windy" else -1.5, 7, n), rng.uniform(0, 5, n)]      # leaves stay behind the actors, never on the lens
    objs = []
    for k in range(n):
        o = sphere(kind, m, scene, 5, 6) if k == 0 else link_instance(objs[0], scene, (0, 0, 0), 1)
        o.scale = {"rain": (.004, .004, .12), "snow": (.018,) * 3, "windy": (.05, .025, .006)}[kind]
        objs.append(o)

    def move(t, b, i):
        for k, o in enumerate(objs):
            x, y, z = p0[k]
            if kind == "windy":
                o.location = ((x + 6 + t * 1.5) % 13 - 6, y, .3 + (z * .5 + .25 * math.sin(t * 2.2 + k)))
                o.rotation_euler = (t * 2 + k, t * 1.3 + k, t)
            else:
                o.location = (x + (.2 * math.sin(t + k) if kind == "snow" else 0), y, (z - t * (.55 if kind == "snow" else 7)) % 5)
    st.moving.append(move)
