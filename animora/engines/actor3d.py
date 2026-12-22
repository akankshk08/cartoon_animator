"""3D characters: skinned tubes for hose limbs, a lathe body, and a facial rig driven by the shared face tracks."""
from __future__ import annotations
import math
import numpy as np
from ..schemas import Character
from .face import FI
from .mesh3d import basis, bezier, capped, grid_faces, lin, material, new_mesh, place, set_verts, sphere, tube
from .skeleton import J, Dims

LIMB_N, RING = 14, 16


def mixh(a, b, t):
    A, B = ([int(h[i:i + 2], 16) for i in (1, 3, 5)] for h in (a, b))
    return "#%02X%02X%02X" % tuple(int(round(x + (y - x) * t)) for x, y in zip(A, B))


def body_material(pal):
    """Fur, belly and clothing on one skin, separated by painted masks."""
    m = material("bodyskin", pal.fur, rough=.75, sheen=.35, bump=.25, noise_scale=20)
    nt = m.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    last = None
    for name, c in (("belly", pal.belly), ("vest", pal.accent)):
        at, gt, mx = (nt.nodes.new(k) for k in ("ShaderNodeAttribute", "ShaderNodeMapRange", "ShaderNodeMix"))
        at.attribute_name = name
        gt.inputs["From Min"].default_value, gt.inputs["From Max"].default_value = -.008, .008
        mx.data_type = "RGBA"
        a, b = (q for q in mx.inputs if q.type == "RGBA" and q.name in "AB")
        a.default_value, b.default_value = (*lin(pal.fur), 1), (*lin(c), 1)
        nt.links.new(at.outputs["Fac"], gt.inputs["Value"])
        nt.links.new(gt.outputs[0], mx.inputs[0])
        if last:
            nt.links.new(last, a)
        last = next(q for q in mx.outputs if q.type == "RGBA")
    nt.links.new(last, bsdf.inputs["Base Color"])
    return m


class Actor3D:
    def __init__(self, ch: Character, scene):
        a, pal = ch.appearance, ch.appearance.palette
        self.ch, self.a, self.d, self.scene = ch, a, Dims(ch), scene
        skin = dict(rough=.72, sheen=.35, sub=.06, noise=.10, noise_scale=18, bump=.22)
        self.fur = material("fur", pal.fur, **skin)
        self.belly = material("belly", pal.belly, **skin)
        self.dark = material("feet", mixh(pal.fur, "#3A2030", .22), **skin)
        self.cloth = material("cloth", pal.accent, rough=.85, sheen=.5, noise=.14, noise_scale=60, bump=.5)
        self.white = material("eye", "#FBFBF7", rough=.12, coat=.6)
        self.iris = material("iris", pal.iris, rough=.2, coat=.8)
        self.black = material("pupil", "#0B0810", rough=.08, coat=1)
        self.shine = material("shine", "#FFFFFF", emit=2.2)
        self.nose_m = material("nose", pal.nose, rough=.18, coat=.7)
        self.mouth_m = material("mouth", "#4A0F1E", rough=.5)
        self.tongue_m = material("tongue", "#E8636F", rough=.35, sub=.1)
        self.teeth_m = material("teeth", "#FFFDF2", rough=.2)
        self.brow_m = material("brow", mixh(mixh(pal.fur, "#1A1026", .72), pal.nose, .3), rough=.8)
        N = lambda name, mats, rows=LIMB_N: new_mesh(name, np.zeros((rows * RING, 3)), grid_faces(rows, RING), mats, scene)
        self.limbs = {k: N(k, self.fur) for k in ("l_arm", "r_arm", "l_leg", "r_leg")}
        self.hands = {s: sphere("hand", self.fur, scene) for s in "lr"}
        self.thumbs = {s: sphere("thumb", self.fur, scene, 10, 12) for s in "lr"}
        self.feet = {s: sphere("foot", self.dark, scene) for s in "lr"}
        self._body(scene)
        self._head(scene, N)
        if a.clothing == "scarf":
            self.scarf = N("scarf", self.cloth, 25)
            self.tails = [N("scarf_tail", self.cloth, 10) for _ in range(2)]
        if a.tail != "none":
            self.tail = sphere("tail", self.belly if a.tail == "puff" else self.fur, scene) if a.tail == "puff" else N("tail", self.fur)

    # ---- build -------------------------------------------------------------------------------------------
    def _body(self, scene):
        self.prof = np.array([(-.52, .03), (-.50, .30), (-.42, .60), (-.26, .86), (-.05, .99), (.15, 1.0), (.36, .92), (.56, .79), (.76, .66), (.95, .54), (1.10, .40), (1.18, .05)])
        h = np.interp(np.linspace(0, 1, 34), np.linspace(0, 1, len(self.prof)), self.prof[:, 0])
        self.prof = np.c_[h, np.interp(h, self.prof[:, 0], self.prof[:, 1])]
        self.prof[1:-1, 1] = np.convolve(self.prof[:, 1], (.25, .5, .25), "valid")
        self.cols = 56
        ang = np.linspace(-math.pi, math.pi, self.cols, endpoint=False)
        H, Q = np.meshgrid(self.prof[:, 0], np.abs(ang), indexing="ij")
        # soft masks painted on the vertices; the shader turns them into clean edges
        belly = 1.0 - np.hypot(Q / 1.0, (H - .20) / .60)
        vest = np.minimum((H + .12) * 2.2, (Q - .46 - .30 * np.clip(.5 - H, 0, 1)) * 1.4) if self.a.clothing == "vest" else H * 0 - 1
        self.puff = 1 + .045 * np.clip(vest * 9, 0, 1)                     # cloth has thickness
        self.body = new_mesh("body", np.zeros((len(h) * self.cols, 3)), grid_faces(len(h), self.cols), body_material(self.ch.appearance.palette), scene, subdiv=1)
        for name, v in (("belly", belly), ("vest", vest)):
            self.body.data.attributes.new(name, "FLOAT", "POINT").data.foreach_set("value", v.ravel().astype(np.float32))

    def _head(self, scene, N):
        a = self.a
        rows, cols = 30, 40
        self.head_uv = [(math.pi / 2 - th, ph) for th in np.linspace(0, math.pi, rows) for ph in np.linspace(-math.pi, math.pi, cols, endpoint=False)]
        self.uv = np.array(self.head_uv)
        self.head = new_mesh("head", np.zeros((rows * cols, 3)), grid_faces(rows, cols), self.fur, scene, subdiv=1)
        self.muzzle = sphere("muzzle", self.belly, scene)
        self.nose = sphere("nose", self.nose_m, scene)
        self.eyes = []
        for s in (1, -1):
            e = {"s": s, "white": sphere("eye", self.white, scene), "iris": sphere("iris", self.iris, scene, 12, 20), "pupil": sphere("pupil", self.black, scene, 12, 20),
                 "shine": sphere("shine", self.shine, scene, 8, 10), "brow": N("brow", self.brow_m, 9)}
            # eyelids: a slightly larger shell that rotates down over the eye
            th, ph = np.linspace(0, math.pi / 2, 9), np.linspace(-math.pi, math.pi, 28, endpoint=False)
            v = np.array([(math.sin(t) * math.cos(p), math.sin(t) * math.sin(p), math.cos(t)) for t in th for p in ph])
            e["lid"] = new_mesh("lid", v, grid_faces(9, 28), self.fur, scene)
            e["low"] = new_mesh("low", v * (1, 1, -1), grid_faces(9, 28), self.fur, scene)
            e["shell"] = v
            self.eyes.append(e)
        k = 17
        self.mk = k
        self.mouth = new_mesh("mouth", np.zeros((5 * k, 3)), grid_faces(5, k, False), self.mouth_m, scene)
        self.tongue = sphere("tongue", self.tongue_m, scene, 12, 16)
        self.teeth = new_mesh("teeth", np.zeros((3 * k, 3)), grid_faces(3, k, False), self.teeth_m, scene)
        self.lip = N("lip", self.brow_m, k)
        self.ears = [N("ear", self.fur, 12) for _ in range(2)] if a.ears != "none" else []
        self.inner = [N("ear_in", self.belly, 12) for _ in range(2)] if a.ears in ("long", "round") else []
        if a.ears == "horns":
            horn = material("horn", "#F0E0BC", rough=.35, coat=.3)
            for e in self.ears:
                e.data.materials[0] = horn
        self.top = []
        if a.topper == "sprout":
            g, leaf = material("stem", "#4E9A3A", rough=.5), material("leaf", "#63B943", rough=.4, sub=.12, coat=.2)
            self.top = [N("stem", g), sphere("leaf", leaf, scene), sphere("leaf", leaf, scene)]
        elif a.topper == "tuft":
            self.top = [N("tuft", self.fur, 8) for _ in range(5)]
        elif a.topper == "cap":
            self.top = [sphere("cap", self.cloth, scene), sphere("brim", self.cloth, scene)]
        if a.glasses:
            self.specs = [N("specs", self.black, 25) for _ in range(2)]

    # ---- pose --------------------------------------------------------------------------------------------
    def pose(self, act, i: int):
        d, j = self.d, act.joints[i]
        yaw, sq = float(act.yaw[i]), float(act.squash[i])
        B = basis(yaw, 0, 0)
        fwd, left, up = B[:, 0], B[:, 1], B[:, 2]
        r = d.limb
        for s, sg in (("l", 1), ("r", -1)):
            sho, elb, hand = (j[J[s + q]] for q in ("_sho", "_elb", "_hand"))
            hip, knee, foot = (j[J[s + q]] for q in ("_hip", "_knee", "_foot"))
            c = capped(LIMB_N)
            set_verts(self.limbs[s + "_arm"], tube(bezier(sho, elb, hand, LIMB_N), r * np.linspace(1.05, .82, LIMB_N) * c, RING))
            set_verts(self.limbs[s + "_leg"], tube(bezier(hip, knee, foot, LIMB_N), r * np.linspace(1.35, 1.0, LIMB_N) * c, RING))
            q = hand - elb
            q = q / max(1e-6, np.linalg.norm(q))
            side = np.cross(q, up)
            side = side / max(1e-6, np.linalg.norm(side))
            place(self.hands[s], np.c_[q, side, np.cross(q, side)], hand + q * r * .35, (r * 1.45, r * 1.25, r * 1.15))
            tv = q * .45 + side * -sg * .55 + up * .55
            tv /= np.linalg.norm(tv)
            place(self.thumbs[s], basis(math.atan2(tv[1], tv[0]), -math.asin(tv[2]), 0), hand + tv * r * 1.30, (r * .72, r * .46, r * .46))
            F = basis(yaw + sg * .16, float(act.foot_pitch[i, 0 if s == "l" else 1]), 0)
            lift = max(0, foot[2] - d.foot)
            place(self.feet[s], F, foot + F[:, 0] * r * .85 - np.array([0, 0, min(r * .22, r * .22 + lift)]), (r * 2.15, r * 1.40, r * .95))
        # body: rings stacked along the spine so it bends and squashes
        hips, neck = j[J["hips"]], j[J["neck"]]
        spine = neck - hips
        L = np.linalg.norm(spine)
        e = spine / max(L, 1e-6)
        f = fwd - e * np.dot(fwd, e)
        if np.linalg.norm(f) < .15:                                 # lying down: forward and spine coincide
            f = -up + e * np.dot(up, e)
        f /= np.linalg.norm(f)
        l = np.cross(e, f)
        g = d.girth / math.sqrt(sq)
        ang = np.linspace(-math.pi, math.pi, self.cols, endpoint=False)
        ring = np.cos(ang)[:, None] * f * .94 + np.sin(ang)[:, None] * l
        v = np.concatenate([hips + e * L * h + ring * (g * w * k)[:, None] + f * g * .06 * math.exp(-((h - .1) / .4) ** 2) for (h, w), k in zip(self.prof, self.puff)])
        v[:, 2] = np.maximum(v[:, 2], .012)
        set_verts(self.body, v)
        if self.a.clothing == "scarf":
            q = np.linspace(0, 2 * math.pi, 25)
            path = neck - e * g * .16 + np.cos(q)[:, None] * f * g * .56 + np.sin(q)[:, None] * l * g * .60
            set_verts(self.scarf, tube(path, np.full(25, g * .19), RING, up=e))
            lag = act.drag[i] * 1.2
            for k, o in enumerate(self.tails):
                a0 = neck - e * g * .20 - f * g * .50 + l * g * (.30 - .34 * k)
                p = bezier(a0, a0 - f * g * .55 - up * g * .5 + lag * .4, a0 - f * g * (.75 + .1 * k) - up * g * (1.25 - .3 * k) + lag, 10)
                set_verts(o, tube(p, capped(10) * g * np.linspace(.13, .21, 10), RING))
        if self.a.tail == "puff":
            place(self.tail, B, hips - f * g * 1.02 + e * g * .10 + act.drag[i] * .15, (g * .40, g * .44, g * .44))
        elif self.a.tail == "long":
            a0 = hips - f * g * .8
            set_verts(self.tail, tube(bezier(a0, a0 - f * g * 1.2 + act.drag[i] * .4, a0 - f * g * 1.6 + up * g * 1.3 + act.drag[i], LIMB_N), capped(LIMB_N) * d.limb * np.linspace(1, .6, LIMB_N), RING))
        self._pose_head(act, i, sq)

    def _pose_head(self, act, i, sq):
        d, a, R = self.d, self.a, self.d.head
        f = act.face[i]
        get = lambda k: float(f[FI[k]])
        H = basis(*(float(q) for q in act.head[i]))
        c = act.joints[i][J["head"]]
        hs = 1 + (sq - 1) * .7
        S = np.array([R * .98 / math.sqrt(hs), R * 1.04 / math.sqrt(hs), R * .97 * hs])
        op, cheek = get("m_open"), get("cheek")

        def on(lon, lat, r=1.0):
            """Point on the head: lon to the character's left, lat up."""
            p = np.array([math.cos(lat) * math.cos(lon), math.cos(lat) * math.sin(lon), math.sin(lat)]) * r
            return c + H @ (p * S)
        lat, lon = self.uv[:, 0], self.uv[:, 1]
        z = np.sin(lat)
        ck = 1 + .06 * np.exp(-((z + .32) / .28) ** 2) * (1 + .5 * cheek)
        jaw = 1 + np.where(z < 0, z * z * .12 * op, 0) * (np.cos(lon) > 0)
        p = np.c_[np.cos(lat) * np.cos(lon) * ck, np.cos(lat) * np.sin(lon) * ck, z * jaw] * S
        set_verts(self.head, c + p @ H.T)
        self.muz = (on(0, -.42, .80), np.array([R * .40, R * .56, R * (.36 + .15 * op)]))
        self.muz = (self.muz[0] - H[:, 2] * R * .10 * op, self.muz[1])
        place(self.muzzle, H, *self.muz)
        place(self.nose, H, on(0, -.13, 1.13), (R * .10, R * .145, R * .10))
        lid, tilt = get("lid"), get("brow_tilt")
        for e in self.eyes:
            s = e["s"]
            base = on(s * .41, .10, .86)
            E = basis(float(act.head[i, 0]) + s * .28, float(act.head[i, 1]) - .06, float(act.head[i, 2]))
            wide = 1 + .10 * max(0, lid - 1)
            es = np.array([R * .20, R * .245, R * .31 * wide])
            place(e["white"], E, base, es)
            gx, gy = -get("gaze_x"), get("gaze_y")
            # look direction on the eyeball: lon to its left, lat up. Toe-in cancels the outward eye angle.
            gl, gt = -s * .20 + gx * .95, -gy * .85
            surf = lambda lo, la, r: base + E @ (np.array([math.cos(la) * math.cos(lo), math.cos(la) * math.sin(lo), math.sin(la)]) * es * r)
            n = E @ np.array([math.cos(gt) * math.cos(gl), math.cos(gt) * math.sin(gl), math.sin(gt)])
            G = basis(math.atan2(n[1], n[0]), -math.asin(np.clip(n[2], -1, 1)), 0)
            pu = get("pupil")
            place(e["iris"], G, surf(gl, gt, .965), (R * .030, R * .155 * min(1.15, pu), R * .165 * min(1.15, pu)))
            place(e["pupil"], G, surf(gl, gt, 1.02), (R * .028, R * .098 * pu, R * .108 * pu))
            place(e["shine"], G, surf(gl, gt, 1.10) + G @ np.array([0, R * .045, R * .06]), (R * .012, R * .036, R * .040))
            # lids: rotate the shell around the eye's side axis
            down = np.clip(1 - lid, 0, 1)
            ang = -1.25 + down * 2.05
            # rotate the unit shell, then stretch it to the eye. Done on vertices: objects cannot store a sheared matrix
            set_verts(e["lid"], base + e["shell"] @ (E @ np.diag(es * 1.07) @ basis(0, 0, s * tilt * .22) @ basis(0, ang, 0)).T)
            up_ang = 1.35 - .75 * max(0, get("smile") - .5) * 2 * (1 if lid > .1 else .3)
            set_verts(e["low"], base + (e["shell"] * (1, 1, -1)) @ (E @ np.diag(es * 1.06) @ basis(0, up_ang, 0)).T)
            bh = .55 + .15 * get("brow_h") + (get("asym") * .18 if s < 0 else 0)
            q = np.linspace(0, 1, 9)
            pts = np.array([on(s * (.14 + .54 * t), bh + tilt * (.13 * t - .14 * (1 - t)) + .07 * math.sin(math.pi * t), 1.05) for t in q])
            set_verts(e["brow"], tube(pts, capped(9) * R * .042 * a.brow * (1 - .3 * np.abs(q - .35)), RING))
        self._pose_mouth(on, H, get, R)
        self._pose_top(on, H, act.drag[i], R)
        if a.glasses:
            for o, s in zip(self.specs, (1, -1)):
                w = np.linspace(0, 2 * math.pi, 25)
                set_verts(o, tube([on(s * .41 + .30 * math.cos(t), .10 + .34 * math.sin(t), 1.22) for t in w], np.full(25, R * .025), RING))

    def _pose_mouth(self, on, H, get, R):
        op, wd, rn, th, tg, sm = (get(k) for k in ("m_open", "m_width", "m_round", "m_teeth", "m_tongue", "smile"))
        W = .40 * wd * (1 - .45 * rn) * (1 + .22 * max(0, sm))
        O = .40 * op
        k = self.mk
        u = np.linspace(-1, 1, k)
        c, (ax, ay, az) = self.muz

        def skin(lon, la, out=1.02):
            """The mouth is drawn on the muzzle's own surface, so it never floats or sinks."""
            y, z = lon * R * 1.02, (la + .40) * R + .10 * R * op
            depth = math.sqrt(max(.06, 1 - (y / ay) ** 2 - (z / az) ** 2))
            return c + H @ np.array([ax * depth * out + R * .004, y, z])
        mid = -.50 + sm * .13 * u * u - get("asym") * .09 * u
        top = mid + O * .16 * (1 - u * u)
        low = mid - O * .95 * np.sqrt(np.maximum(0, 1 - u * u)) - (.010 if op > .03 else 0)
        rows = []
        for r in np.linspace(0, 1, 5):
            rows += [skin(a * W, t + (b - t) * r) for a, t, b in zip(u, top, low)]
        show = op > .035
        if show:
            set_verts(self.mouth, rows)
        self.mouth.hide_render = not show
        loop = [skin(a * W, t, 1.03) for a, t in zip(u, top)]
        set_verts(self.lip, tube(loop, capped(k) * R * .017, RING))
        teeth = show and (th > .15 or op > .55)
        self.teeth.hide_render = not teeth
        if teeth:
            h = min(.45, .25 + .3 * th)
            set_verts(self.teeth, [skin(a * W * .90, t - (t - b) * q * h, 1.045) for q in (0, .5, 1) for a, t, b in zip(u, top, low)])
        tongue = show and (tg > .2 or op > .5)
        self.tongue.hide_render = not tongue
        if tongue:
            place(self.tongue, H, skin(0, float(low[k // 2]) + O * .26, 1.0), (R * .035, R * W * .60, R * O * .30))

    def _pose_top(self, on, H, drag, R):
        a = self.a
        up, left, fwd = H[:, 2], H[:, 1], H[:, 0]
        for n, s in enumerate((1, -1)):
            if not self.ears:
                break
            if a.ears == "long":
                b = on(s * 1.45, .80, .93)
                tip = b + left * s * R * .52 - up * R * .98 + drag * 1.5
                knee = b + left * s * R * .62 + up * R * .34 + drag * .5
                t = np.linspace(0, 1, 12)[:, None]
                path, w = (1 - t) ** 2 * b + 2 * t * (1 - t) * knee + t * t * tip, R * np.array([.05, .14, .20, .25, .29, .315, .33, .33, .31, .26, .17, .02])
            elif a.ears == "round":
                b = on(s * 1.25, .85, .85)
                path = b + np.linspace(0, 1, 12)[:, None] * (left * s * .5 + up * .62) * R + drag * .2
                w = R * .38 * np.sin(np.linspace(.35, math.pi - .02, 12))
            elif a.ears == "pointed":
                b = on(s * 1.1, .85, .85)
                path = b + np.linspace(0, 1, 12)[:, None] * ((left * s * .30 + up * .85) * R + drag * .3)
                w = R * np.linspace(.32, .015, 12)
            else:
                b = on(s * .95, .85, .88)
                t = np.linspace(0, 1, 12)[:, None]
                path = b + t * left * s * R * .42 + (t ** 1.5) * up * R * .62
                w = R * np.linspace(.17, .01, 12)
            v = tube(path, w, RING, up=fwd)
            flat = .42 if a.ears != "horns" else 1.0
            cen = np.repeat(path, RING, axis=0)
            q = v - cen
            v = cen + q - np.outer(q @ fwd, fwd) * (1 - flat)
            set_verts(self.ears[n], v)
            if self.inner:
                p2 = path + fwd * (w * .30)[:, None]
                v2 = tube(p2, w * .62 * capped(12), RING, up=fwd)
                c2 = np.repeat(p2, RING, axis=0)
                q = v2 - c2
                set_verts(self.inner[n], c2 + q - np.outer(q @ fwd, fwd) * .72)
        if a.topper == "sprout":
            b = on(0, 1.5, .96)
            t = b + up * R * .42 + drag * .9
            set_verts(self.top[0], tube(bezier(b, (b + t) / 2 + left * R * .05, t, LIMB_N), capped(LIMB_N) * R * .050, RING))
            for o, s in zip(self.top[1:], (1, -1)):
                v = left * s * .80 + up * .48 + drag * .8
                v /= np.linalg.norm(v)
                place(o, basis(math.atan2(v[1], v[0]), -math.asin(np.clip(v[2], -1, 1)), .5 * s), t + v * R * .27, (R * .29, R * .16, R * .045))
        elif a.topper == "tuft":
            for q, o in enumerate(self.top):
                k = (q - 2) / 2
                b = on(k * .5 + math.pi * (q % 2) * .0, 1.45 - abs(k) * .28, .92) - fwd * R * .1 * (q % 2)
                tip = b + (up * (.46 - .12 * abs(k)) + left * k * .30) * R + drag * .6
                set_verts(o, tube(bezier(b, (b + tip) / 2 + left * k * R * .06, tip, 8), R * np.linspace(.15, .01, 8), RING))
        elif a.topper == "cap":
            place(self.top[0], H, on(0, .9, .28), (R * 1.0, R * 1.08, R * .92))
            place(self.top[1], H, on(0, .62, 1.18), (R * .48, R * .56, R * .05))


class Prop3D:
    def __init__(self, p, scene):
        self.p = p
        m = lambda *a, **k: material("prop", *a, **k)
        if p.kind == "mango":
            self.main = sphere("mango", m(p.colour, rough=.28, coat=.45, sub=.10, noise=1, noise_scale=1.1, colour2="#E4572E"), scene, 24, 32)
            v = np.array([q.co[:] for q in self.main.data.vertices])
            v *= (1.0 + .06 * v[:, :1]) * np.array([1.04, .86, .92])
            set_verts(self.main, v)
            self.extra = [(sphere("stem", m("#6B4226"), scene, 8, 10), (0, 0, .95), (.07, .07, .20)), (sphere("leaf", m("#5FB04A", rough=.4), scene), (.36, 0, 1.12), (.40, .20, .05))]
        elif p.kind in ("box", "book"):
            h = 1 if p.kind == "box" else .25
            c = [(x, y, z * h) for z in (-1, 1) for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
            self.main = new_mesh("box", c, [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], m(p.colour, rough=.7, noise=.3, noise_scale=3), scene, smooth=False)
            b = self.main.modifiers.new("b", "BEVEL")
            b.width, b.segments = .06, 3
            self.extra = []
        else:
            self.main = sphere("ball", m(p.colour, rough=.3, coat=.5, emit=3 if p.kind == "lantern" else 0), scene, 24, 32)
            self.extra = []

    def pose(self, t, i):
        from mathutils import Matrix, Vector
        r, a, ax = self.p.size, float(t["roll"][i]), float(t["axis"][i])
        axis = Vector((-math.sin(ax), math.cos(ax), 0))
        rot = Matrix.Rotation(a, 3, axis)
        m = np.array(rot)
        pos = t["pos"][i]
        place(self.main, m, pos, (r, r, r))
        for o, off, sc in self.extra:
            place(o, m, pos + m @ (np.array(off) * r), np.array(sc) * r)
