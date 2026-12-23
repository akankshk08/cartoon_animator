"""Heads: skulls, muzzles, hinged jaws, beaks, ears, manes and hair, in units of the head's radius."""
from __future__ import annotations
import math
import numpy as np
from .anatomy import Mark, Part, Patch, ball, on_skin, seed_of, tube
from .face import FI
from .rigs import manner
from .skeleton import J, Dims

# eyes: sideways angle, height, size, and how far out they sit
EYES = {"button": (.40, .10, 1.0, .88), "short": (.44, .20, .86, .90), "long": (.52, .34, .84, .90), "pig": (.50, .26, .76, .90), "jaw": (.66, .62, .72, .96), "serpent": (.74, .50, .80, .92), "beak": (.62, .20, 1.0, .88), "human": (.37, .05, .70, .92)}
HINGED = ("long", "jaw", "serpent", "beak")


def basis(yaw, pitch, roll):
    f = np.array([math.cos(yaw) * math.cos(pitch), math.sin(yaw) * math.cos(pitch), -math.sin(pitch)])
    l0 = np.array([-math.sin(yaw), math.cos(yaw), 0])
    u0 = np.cross(f, l0)
    c, s = math.cos(roll), math.sin(roll)
    return np.c_[f, l0 * c + u0 * s, u0 * c - l0 * s]


class Head:
    """Where things sit on this head in one frame."""

    def __init__(self, ch, act, i: int):
        self.ch, self.a, self.d = ch, ch.appearance, Dims(ch)
        self.R, self.i, self.act = self.d.head, i, act
        self.c = act.joints[i, J["head"]]
        self.B = basis(*(float(v) for v in act.head[i]))
        k = 1 + (float(act.squash[i]) - 1) * .7
        self.skull = np.array(self.d.spec.skull) * np.array([.98, 1.03, .97]) * np.array([1 / math.sqrt(k), 1 / math.sqrt(k), k])
        self.get = lambda name: float(act.face[i, FI[name]])
        self.drag = act.drag[i]
        self.open = self.get("m_open")
        self.muz = {"button": ((.52, 0, -.40), (.48, .56, .37)), "short": ((.62, 0, -.38), (.52, .54, .36)), "pig": ((.52, 0, -.44), (.52, .56, .36)), "human": ((0, 0, 0), self.skull)}.get(self.a.snout)

    def w(self, p):
        """Head units to world."""
        return self.c + (np.asarray(p, float) * self.R) @ self.B.T

    def eye(self, s: int):
        """Centre, outward axes and radius of an eye; s = 1 is the character's left."""
        lon, lat, size, out = (.52, .72, 1.05, 1.02) if self.a.species == "frog" else EYES[self.a.snout]
        n = np.array([math.cos(lat) * math.cos(lon), s * math.cos(lat) * math.sin(lon), math.sin(lat)])
        return self.w(n * self.skull * out), n, size

    def on(self, lon, lat, r=1.0):
        return self.w(np.array([math.cos(lat) * math.cos(lon), math.cos(lat) * math.sin(lon), math.sin(lat)]) * self.skull * r)

    def lips(self, k=17):
        """The mouth's half width, and the height of both lips across it (u = -1..1), in head units."""
        g, op, sm = self.get, self.open, self.get("smile")
        u = np.linspace(-1, 1, k)
        W, O = .40 * g("m_width") * (1 - .45 * g("m_round")) * (1 + .22 * max(0, sm)), .40 * op
        mid = -.50 + (-.14 if self.a.snout == "pig" else 0.0) + sm * .13 * u * u - g("asym") * .09 * u
        top = mid + O * .16 * (1 - u * u)
        low = mid - O * .95 * np.sqrt(np.maximum(0, 1 - u * u)) - (.010 if op > .03 else 0)
        return u * W, top, low

    def skin(self, y, z, out=1.02):
        """Points on the muzzle's own surface, so that the mouth never floats or sinks."""
        c, r = np.array(self.muz[0], float), np.array(self.muz[1], float)
        if self.a.snout != "human":
            c, r = c - (0, 0, .10 * self.open), r + (0, 0, .15 * self.open)
        q = np.sqrt(np.maximum(.06, 1 - ((y - c[1]) / r[1]) ** 2 - ((z - c[2]) / r[2]) ** 2))
        return self.w(np.c_[c[0] + r[0] * q * out, y, z])

    def mouth(self, k=17):
        y, top, low = self.lips(k)
        return self.skin(y, top), self.skin(y, low)


def hinge(p, at, angle):
    """Rotates jaw points downward around a hinge. angle > 0 opens."""
    c, s = math.cos(angle), math.sin(angle)
    q = np.asarray(p, float) - at
    return np.c_[q[:, 0] * c + q[:, 2] * s, q[:, 1], -q[:, 0] * s + q[:, 2] * c] + at


def head_parts(ch, act, i: int) -> tuple[Head, list]:
    h = Head(ch, act, i)
    a, B, R, w = h.a, h.B, h.R, h.w
    up, left, fwd = B[:, 2], B[:, 1], B[:, 0]
    skull = ball("skull", h.c, B, h.skull * R, "fur", 17, group="head")
    out: list = [skull]
    T = lambda name, pts, r, colour, n=12, **k: out.append(tube(name, w(np.asarray(pts, float)), np.array(r) * R, colour, n, up=k.pop("up", up), **{"group": "head", **k}))
    O = lambda name, c, size, colour, **k: out.append(ball(name, w(c), B, np.array(size) * R, colour, **{"group": "head", **k}))
    op, kind = h.open, a.snout
    ang = op * {"long": .50, "jaw": .62, "serpent": .72, "beak": .55}.get(kind, 0)
    if kind in ("button", "short"):
        (c, s) = h.muz
        O("muzzle", np.array(c) - (0, 0, .10 * op), np.array(s) + (0, 0, .15 * op), "belly" if a.species != "robot" else "belly", line=.35)
        if kind == "short":
            T("bridge", [(.55, 0, .30), (.92, 0, .06), (1.06, 0, -.12)], [.26, .20, .13], "fur", 8, line=0)
        O("nose", (1.16, 0, -.15) if kind == "short" else (1.03, 0, -.14), (.10, .185, .115) if kind == "short" else (.09, .14, .09), "nose", line=.7)
    elif kind == "human":
        T("nose", [(.96, 0, .04), (1.05, 0, -.08), (1.02, 0, -.15)], [.05, .085, .07], "dark", 7, line=0)
    elif kind == "pig":
        (c, s) = h.muz
        O("chin", np.array(c) - (0, 0, .10 * op), np.array(s) + (0, 0, .15 * op), "belly", line=.35)
        T("snout", [(.55, 0, -.10), (1.0, 0, -.13), (1.36, 0, -.14)], [.50, .40, .37], "fur", 11, ends=(1, .22))
        O("disc", (1.40, 0, -.14), (.07, .37, .31), "nose_light", line=.9)
        for s_ in (1, -1):
            O(f"nostril{s_}", (1.46, s_ * .13, -.14), (.03, .065, .10), "nose", line=0)
    elif kind == "long" and a.species == "elephant":
        sway = h.drag @ np.c_[fwd, left, up] / R
        t = act.joints[i, 0, 0] * 2 + i * .05
        T("trunk_nose", [(.62, 0, -.12), (1.25, 0, -.30), (1.50, .08 * math.sin(t) + sway[1] * .5, -1.0), (1.45, .16 * math.sin(t) + sway[1], -1.75), (1.78 + .1 * math.sin(t * .7), .2 * math.sin(t) + sway[1], -2.05)], [.46, .38, .31, .26, .22], "fur", 24)
        T("jaw", hinge([(.30, 0, -.52), (.78, 0, -.60), (1.02, 0, -.62)], (.2, 0, -.4), op * .5), [.40, .32, .16], "belly", 8, line=.5)
        for s_ in (1, -1):
            T(f"tusk{s_}", [(.72, s_ * .34, -.42), (1.22, s_ * .42, -.72), (1.62, s_ * .36, -.62)], [.12, .10, .02], "horn", 9)
    elif kind == "long":
        horse = a.species in ("horse", "deer", "cow")
        tip = (1.72, 0, -.34 if horse else -.24)
        T("mouth_in", hinge([(.35, 0, -.46), (1.0, 0, -.45), (1.42, 0, -.44)], (.3, 0, -.42), ang * .5), [.30, .26, .15], "mouth", 9, wide=1.0, tall=max(.12, ang * 1.1), line=0)
        T("tongue", hinge([(.6, 0, -.46), (1.1, 0, -.44), (1.42, 0, -.45)], (.3, 0, -.42), ang * .85), [.16, .17, .10], "tongue", 8, tall=.35, line=.3)
        T("jaw", hinge([(.25, 0, -.52), (.85, 0, -.52), (1.50, 0, -.48)], (.25, 0, -.42), ang), [.40, .26, .15], "belly" if not horse else "fur", 10, tall=.62)
        T("snout", [(.35, 0, -.20), (.95, 0, -.20), (tip[0] - .32, 0, tip[2] + .04), tip], [.50, .38, .29 if not horse else .36, .24 if not horse else .33], "fur", 14, wide=.92, tall=.88)
        T("cheeks", [(.30, 0, -.28), (.95, 0, -.31), (1.60, 0, -.35)], [.66, .36, .21], "belly", 10, wide=.95, tall=.55, on="snout", line=0)
        O("nose", (tip[0] + .10, 0, tip[2] + .10), (.13, .16, .125), "nose", line=.7)
    elif kind == "jaw":
        T("mouth_in", hinge([(.2, 0, -.30), (1.0, 0, -.27), (1.72, 0, -.24)], (.1, 0, -.30), ang * .5), [.52, .44, .26], "mouth", 9, tall=max(.10, ang * .9), line=0)
        T("tongue", hinge([(.5, 0, -.34), (1.1, 0, -.29), (1.6, 0, -.27)], (.1, 0, -.30), ang * .80), [.24, .26, .14], "tongue", 8, tall=.30, line=.3)
        T("jaw", hinge([(.02, 0, -.44), (.9, 0, -.42), (1.80, 0, -.32)], (.1, 0, -.32), ang), [.68, .50, .28], "belly", 12, tall=.40)
        T("snout", [(.20, 0, -.02), (.95, 0, -.01), (1.60, 0, -.02), (1.94, 0, -.08)], [.68, .54, .42, .30], "fur", 15, wide=1.0, tall=.66)
        for s_ in (1, -1):
            O(f"nostril{s_}", (1.84, s_ * .16, .16), (.09, .07, .07), "fur", line=.6)
            for q, x in enumerate(np.linspace(.75, 1.82, 6)):
                y = s_ * np.interp(x, [.2, .95, 1.6, 1.94], [.66, .50, .37, .22])
                T(f"tooth{s_}{q}", [(x, y, -.20), (x + .02, y * .98, -.36)], [.062, .012], "teeth", 4, line=.5)
            for q, x in enumerate(np.linspace(.95, 1.65, 4)):
                y = s_ * np.interp(x, [.1, .9, 1.8], [.56, .42, .20])
                T(f"fang{s_}{q}", hinge([(x, y, -.32), (x + .02, y * .98, -.18)], (.1, 0, -.32), ang), [.055, .012], "teeth", 4, line=.5)
            O(f"ridge{s_}", (.40, s_ * .44, .70), (.34, .26, .13), "pattern", line=.7)
    elif kind == "serpent":
        T("mouth_in", hinge([(.1, 0, -.20), (.8, 0, -.19), (1.24, 0, -.18)], (.0, 0, -.20), ang * .5), [.62, .52, .24], "mouth", 9, tall=max(.08, ang * .85), line=0)
        flick = max(0, math.sin(i / act_fps(act) * 5.1)) ** 6 * (1 - min(1, op * 3)) + min(1, op * 2) * .5
        if flick >= 0:
            L = .25 + .75 * flick
            T("tongue", [(.7, 0, -.22), (1.25, 0, -.20), (1.25 + .55 * L, 0, -.20 - .04 * L)], [.05, .045, .04], "tongue", 7, line=.5)
            for s_ in (1, -1):
                T(f"fork{s_}", [(1.25 + .52 * L, 0, -.20 - .04 * L), (1.25 + .85 * L, s_ * .13 * L, -.20 + .03 * L)], [.035, .01], "tongue", 4, line=.4)
        T("jaw", hinge([(-.05, 0, -.30), (.75, 0, -.28), (1.30, 0, -.22)], (.0, 0, -.22), ang), [.86, .66, .28], "belly", 11, tall=.28)
        T("snout", [(-.10, 0, -.06), (.62, 0, -.05), (1.15, 0, -.06), (1.42, 0, -.09)], [.92, .74, .50, .30], "fur", 14, tall=.52)
        for s_ in (1, -1):
            O(f"nostril{s_}", (1.36, s_ * .14, .08), (.03, .035, .03), "nose", line=0)
            if op > .02 or True:
                T(f"fang{s_}", [(1.02, s_ * .24, -.16), (1.04, s_ * .23, -.16 - .24 * min(1, op * 2.5) - .01)], [.05, .012], "teeth", 4, line=.4)
    elif kind == "beak":
        big = {"penguin": 1.2, "owl": .8}.get(a.species, 1.0)
        long = 1.0 if a.species != "owl" else .72
        T("jaw", hinge([(.62, 0, -.32), (1.0, 0, -.33), (.95 + .45 * long, 0, -.34)], (.6, 0, -.26), ang), [.25 * big, .17 * big, .03], "nose", 8, tall=.55)
        T("mouth_in", hinge([(.6, 0, -.27), (1.0, 0, -.27), (.95 + .30 * long, 0, -.27)], (.6, 0, -.26), ang * .5), [.18, .13, .03], "mouth", 7, tall=max(.08, ang), line=0)
        T("snout", [(.62, 0, -.12), (1.05, 0, -.12), (1.02 + .62 * long, 0, -.34)], [.32 * big, .23 * big, .03], "nose", 10, tall=.85)
    ears(h, T)
    hair(h, T, O, out)
    if a.pattern == "stripes":
        for x, th in ((.62, 0.0), (.56, .42), (.56, -.42), (.44, .95), (.44, -.95)):
            q, m = on_skin(skull, np.linspace(x, x + .16, 5), np.full(5, th), 1.015)
            out.append(Mark(q, m, R * .055 * np.array([.4, 1, 1.1, .8, .2]), "pattern", "skull", "head"))
        for s_ in (1, -1):
            for q0 in (1.55, 1.95):
                q, m = on_skin(skull, np.linspace(.55, .74, 5), np.full(5, q0 * s_), 1.015)
                out.append(Mark(q, m, R * .05 * np.array([.9, 1.1, 1, .6, .1]), "pattern", "skull", "head"))
    elif a.pattern == "spots" and a.species != "deer":
        out += [Mark(*on_skin(skull, u + np.linspace(-.02, .02, 3), np.full(3, th), 1.015), R * .07 * np.array([.7, 1, .7]), "pattern", "skull", "head") for u, th in ((.60, .3), (.64, -.25), (.42, .8), (.44, -.9), (.30, .1), (.5, 1.5), (.5, -1.6))]
    if a.species in ("lion", "tiger", "leopard", "cat", "mouse", "fox", "rabbit"):
        x0 = 1.0 if kind != "long" else 1.45
        for s_ in (1, -1):
            for q in range(3):
                T(f"whisker{s_}{q}", [(x0, s_ * .30, -.32 - .06 * q), (x0 - .10, s_ * .80, -.24 - .13 * q), (x0 - .32, s_ * 1.20, -.22 - .20 * q)], [.013, .010, .004], "whisker", 6, line=0)
    return h, out


def act_fps(act) -> float:
    return getattr(act, "fps", 24.0)


def ears(h: Head, T, ):
    a = h.a
    if a.ears == "none":
        return
    D = ((h.act.x_ears[h.i] if h.act.x_ears is not None else h.drag) @ h.B) / h.R
    back = np.clip(-h.get("smile") * .5 + max(0, -h.get("brow_h")) * .3, 0, .6)       # sad, scared or cross ears fold back
    k = {"elephant": 1.9, "mouse": 1.45, "owl": .55}.get(a.species, 1.0)
    for s in (1, -1):
        if a.ears == "long":
            b = np.array([.02, s * .42, .84])
            mid, tip = b + (-.10 - back * .5, s * .22, .85 - back * .5), b + (-.18 - back * 1.3, s * .42, 1.55 - back)
            p, r, flat = [b - (0, 0, .15), mid + D * .3, tip + D * 1.2], [.15, .28, .30, .22, .04], .34
        elif a.ears == "round":
            b = np.array([-.02 - back * .15, s * .70, .72])
            p, r, flat = [b * .72, b + np.array([-.02, s * .20, .20]) * k, b + np.array([-.04, s * .42, .44]) * k], np.array([.24, .36, .34, .20]) * k, .36
        elif a.ears == "pointed":
            b = np.array([.02 - back * .2, s * .56, .74])
            p, r, flat = [b - (0, 0, .12), b + np.array([-.02 - back * .2, s * .10, .34]) * k, b + np.array([-.08 - back * .5, s * .20 / k, .86 - back * .35]) * k + D * .4], np.array([.34, .27, .02]) * k ** .6, .36
        elif a.ears == "flop":
            b = np.array([.02, s * .66, .66])
            drop = {"pig": (.52, .30, -.02), "elephant": (-.40, .80, -1.35)}.get(a.species, (.06, .48, -1.0))
            p, r, flat = [b, b + np.array([.02, s * (.34 if a.species == 'pig' else .44), .20 if a.species == 'pig' else .02]) * k, b + np.array([drop[0], s * drop[1], drop[2]]) * (1 if k == 1 else 1.25) + D * .9], np.array([.18, .32, .34, .16]) * (1 if k == 1 else 1.7), .30
        elif a.ears == "human":
            b = np.array([-.04, s * .98, -.02])
            p, r, flat = [b - (0, 0, .14), b + (0, s * .05, .02), b + (-.02, s * .03, .18)], [.09, .15, .12], .8
        else:
            b = np.array([-.10, s * .46, .78])
            p, r, flat = [b, b + (-.18, s * .22, .42), b + (-.05, s * .30, .95)], [.17, .12, .015], 1.0
        colour = "horn" if a.ears == "horns" else "fur"
        T(f"ear{s}", p, r, colour, 12, up=h.B[:, 0], tall=flat, group="ear")
        if a.ears in ("long", "round", "pointed", "flop") and a.species not in ("pig", "owl"):
            q = np.asarray(p) + np.array([.055 * k, 0, .02])
            T(f"inner{s}", q, np.asarray(r) * .62, "inner", 10, up=h.B[:, 0], tall=flat * .9, group="ear", line=0, on=f"ear{s}")


def hairline(h: Head, sides: float = 0) -> Patch:
    """Hair on the scalp: it reaches the forehead in front, the ears at the sides and the nape behind. sides: how much further it falls behind the ears."""
    ax = np.array([-.42, 0, .907])
    side, front = np.array([0, 1.0, 0]), np.array([.907, 0, .42])
    f = np.linspace(0, 2 * math.pi, 33)
    reach = 1.35 - .26 * np.cos(f) - .04 * np.cos(2 * f) + sides * np.exp(-((np.minimum(f, 2 * math.pi - f) - 1.95) / .62) ** 2)
    t = np.linspace(.01, 1, 9)[:, None] * reach
    n = np.cos(t)[..., None] * ax + np.sin(t)[..., None] * (np.cos(f)[:, None] * front + np.sin(f)[:, None] * side)
    p = h.w((n * h.skull * 1.02).reshape(-1, 3)).reshape(n.shape)
    return Patch("scalp", p, n @ h.B.T, "pattern", "skull")


def hair(h: Head, T, O, out):
    a = h.a
    D = ((h.act.x_mane[h.i] if h.act.x_mane is not None else h.drag) @ h.B) / h.R
    if a.hair in ("short", "long", "bun", "spiky", "curly"):
        out.append(hairline(h))
    if a.species == "deer":
        for s in (1, -1):
            T(f"antler{s}", [(-.02, s * .34, .86), (-.18, s * .62, 1.35), (.05, s * .78, 1.95)], [.09, .075, .03], "horn", 9, group="ear")
            T(f"tine{s}", [(-.14, s * .60, 1.30), (.18, s * .52, 1.62)], [.06, .02], "horn", 6, group="ear")
    if a.species == "cow":
        for s in (1, -1):
            T(f"horn{s}", [(.0, s * .46, .84), (.0, s * .86, 1.04), (.04, s * .92, 1.42)], [.15, .12, .02], "horn", 8, group="ear")
    if a.species == "frog":
        for s in (1, -1):
            O(f"bump{s}", np.array([.56, s * .33, .66]) * h.skull, (.36, .36, .36), "fur")
    if a.hair == "mane":
        O("mane_back", (-.42, 0, -.18), (.86, 1.42, 1.44), "pattern", group="mane")
        for q in range(16):
            th = 2 * math.pi * (q + .5) / 16
            y, z = math.sin(th), math.cos(th)
            L = 1.62 + .20 * ((q * 7) % 3 - 1) + .32 * max(0, -z)
            b = np.array([.05, y * .92, z * .92 - .05])
            T(f"mane{q}", [b, b * (1, 1.32, 1.32) + (-.02, 0, 0) + D * .15, np.array([-.16, y * L, z * L - .10]) + D * .6], [.34, .36, .05], "pattern", 9, group="mane", line=.8)
        for q in (-1, 0, 1):
            T(f"fringe{q}", [(.12, q * .26, .92), (.50, q * .34, 1.02), (.72, q * .44, .72)], [.20, .20, .03], "pattern", 8, group="over", line=.8)
    elif a.hair == "spiky":
        O("hair", (-.18, 0, .20), (.98, 1.08, .90), "pattern", group="mane")
        for q in range(9):
            y = -.80 + .2 * q
            back = q % 2
            T(f"spike{q}", [(.10 - .4 * back, y * .8, .84 - .3 * abs(y)), (.16 - .5 * back, y, 1.12 - .3 * abs(y)), np.array([.36 - 1.0 * back, y * 1.25, 1.42 - .45 * abs(y)]) + D * .3], [.24, .19, .02], "pattern", 7, group="over" if not back else "mane", line=.8)
    elif a.hair == "curly":
        for q in range(13):
            th = -2.0 + 4.0 * q / 12
            O(f"curl{q}", (-.10 + .32 * (q % 2), math.sin(th) * .92, .30 + .72 * math.cos(th)), (.34, .34, .32), "pattern", group="mane" if q % 2 == 0 else "over", line=.7)
        O("hair", (-.26, 0, .16), (.92, 1.06, .92), "pattern", group="mane")
    elif a.hair in ("short", "long", "bun"):
        O("hair", (-.16, 0, .20), (1.00, 1.12, .94), "pattern", group="mane")
        if a.hair == "bun":
            O("bun", (-.55, 0, 1.02), (.42, .44, .40), "pattern", group="mane")
        if a.hair == "long":
            for q in (-1, 0, 1):
                T(f"lock{q}", [(-.45, q * .52, .30), (-.62, q * .72, -.75) + D * .3, (-.50, q * .74, -1.75) + D * 1.1], [.50, .48, .30, .08], "pattern", 12, group="mane")
        for q, (y0, y1, z1) in enumerate(((.10, .72, .34), (-.05, .30, .46), (-.12, -.26, .46), (-.16, -.70, .32))):
            T(f"fringe{q}", [(.30, y0, 1.02), (.80, (y0 + y1) / 2, .86), (.90 - abs(y1) * .30, y1, z1)], [.22, .24, .05], "pattern", 8, group="over", line=.8)
    elif a.hair == "crest" and a.species == "horse":
        T("forelock", [(.0, 0, .98), (.55, .10, .95), (.90, .20, .42)], [.22, .20, .04], "pattern", 8, group="over", line=.8)
    if a.species in ("fox", "wolf", "tiger", "leopard", "cat"):                 # cheek ruffs
        full = manner(h.ch)["cheeks"]
        for s in (1, -1):
            for q in range(2):
                T(f"ruff{s}{q}", [(.10, s * .80, -.22 - .20 * q), (-.02, s * (1.08 + .10 * full), (-.36 - .22 * q) * (1 - .12 * full)), (-.12, s * (1.32 - .14 * q + .26 * full), (-.52 - .26 * q) * (1 - .22 * full))], np.array([.28, .20, .02]) * (1 + .28 * full), "belly", 7, group="mane", line=.8)
    if a.topper in ("tuft", "sprout"):
        for q in (-1, 0, 1):
            T(f"tuft{q}", [(.10, q * .10, .90), (.02, q * .22, 1.18), np.array([-.10, q * .42, 1.42 - .1 * abs(q)]) + D * .5], [.15, .12, .02], "fur" if a.topper == "tuft" else "pattern", 7, group="over", line=.8)
    elif a.topper == "cap":
        O("cap", (-.06, 0, .46), (1.02, 1.08, .66), "cloth", group="over")
        O("brim", (.86, 0, .62), (.48, .60, .06), "cloth", group="over")


def colours(ch) -> dict[str, str]:
    p = ch.appearance.palette
    a = ch.appearance

    def mixh(x, y, t):
        A, B = ([int(q[k:k + 2], 16) for k in (1, 3, 5)] for q in (x, y))
        return "#%02X%02X%02X" % tuple(int(round(u + (v - u) * t)) for u, v in zip(A, B))
    pat = p.pattern or mixh(p.fur, "#1A1026", .55)
    return {"fur": p.fur, "belly": p.belly, "accent": p.accent, "nose": p.nose, "iris": p.iris, "pattern": pat, "cloth": p.accent, "cloth2": p.cloth2 or "#3E4A6B", "shoe": "#5A3A2E" if a.rig == "human" else mixh(p.fur, "#2A1A26", .4),
            "dark": mixh(p.fur, "#3A2030", .22), "hoof": mixh(p.nose, "#2A1E22", .5), "horn": "#F1E3C0", "teeth": "#FFFDF2", "mouth": "#5A1626", "tongue": "#E8636F", "inner": mixh(p.belly, "#E88A7A", .45), "nose_light": mixh(p.fur, p.nose, .45),
            "leg": p.nose, "whisker": mixh(p.belly, "#FFFFFF", .4)}


__all__ = ["Head", "Part", "colours", "head_parts", "seed_of", "HINGED"]
