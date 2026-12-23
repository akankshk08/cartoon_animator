"""Weight, friction and contact. Two styles share one solver: 'grounded' uses believable numbers, 'cartoon' exaggerates
effort, bounce and slide. Objects only move while something acts on them."""
from __future__ import annotations
import math
from dataclasses import dataclass, replace
import numpy as np
from .skeleton import LOG_TURN

G = 9.81
DENSITY = {"mango": 950, "ball": 35, "box": 90, "book": 600, "lantern": 300, "rock": 900, "log": 420, "barrel": 260, "apple": 850, "chest": 380, "egg": 900, "scroll": 200, "stick": 500, "gem": 2600}
ROUND = {"mango", "ball", "apple", "egg", "rock", "log", "barrel"}          # these roll; the others slide
TALL = {"box": 1.0, "book": .28, "chest": .75, "log": 1.0, "barrel": 1.25, "scroll": .25, "stick": .16}


@dataclass(frozen=True)
class Style:
    slide: float          # friction coefficient for sliding objects
    roll: float
    bounce: float         # restitution
    strain: float         # how much effort shows before a heavy object moves


STYLES = {"cartoon": Style(.30, .05, .62, 1.0), "grounded": Style(.55, .10, .38, .55)}


def mass(p) -> float:
    if p.mass:
        return p.mass
    return DENSITY[p.kind] * 4.19 * p.size ** 3 * TALL.get(p.kind, 1.0)


def strength(ch) -> float:
    """Kilograms this character moves comfortably."""
    return 38 * ch.motion.weight * ch.appearance.height ** 1.5


@dataclass(frozen=True)
class Contact:
    """How a character meets an object it pushes or pulls."""
    lean: float
    drop: float
    off: float            # root to object centre
    height: float         # contact height


def side_of(p, z: float) -> float:
    """How far the surface of an object lies from its middle at height z: a round thing is widest half way up."""
    r = math.sqrt(max(.16 * p.size ** 2, p.size ** 2 - (z - p.size) ** 2)) if p.kind in ROUND else p.size
    return r / math.cos(LOG_TURN) if p.kind == "log" else r


def slant(p) -> float:
    """A log lies turned across its way: how much further back its surface is for every metre to the left of its middle."""
    return math.tan(LOG_TURN) if p.kind == "log" else 0.0


def effort(h: "Haul", t):
    """How hard the weight is thrown in, t seconds into a push or pull: -1 gathered, +1 stretched out behind the load. One wave for
    each try. The first ones fail and sink back; the last one is at its fullest when the load gives, and then runs out."""
    t = np.asarray(t, float)
    u = np.clip((t - h.t_grip) / max(.1, h.t_move - h.t_grip), 0, 1) * h.tries
    q = np.where(u >= h.tries, 1.0, u % 1.0)
    last = u >= h.tries - 1
    s = lambda a, b: np.clip((q - a) / (b - a), 0, 1) ** 2 * (3 - 2 * np.clip((q - a) / (b - a), 0, 1))
    wave = -s(0, .38) + 2 * s(.38, .78 if h.tries > 1 else 1.0) - np.where(last, 0, s(.86, 1.0) * 1.0)
    done = np.clip((t - h.t_move) / .55, 0, 1)
    return np.where(t < h.t_grip, 0, np.where(t > h.t_move, 1 - 1.0 * done * done * (3 - 2 * done), wave))


def contact(d, p) -> Contact:
    r, top = p.size, p.size * (1.45 if p.kind in ROUND else 1 + TALL.get(p.kind, 1.0))
    if d.family == "quad":
        z = min(max(r * .9, d.head * .8), top)
        return Contact(.45, .17 * d.leg, d.half + (d.neck + d.head * .5) * .80 + d.mouth * .80 + side_of(p, z), z)
    if d.family == "snake":
        return Contact(.05, d.H * .30, d.H * .28 + d.mouth * .9 + r, min(max(r, d.head * .75), top))
    if d.hands == "mouth":
        z = min(top, max(r, d.head))
        return Contact(.35, .12 * d.leg, d.torso * math.sin(d.lean + .35) + d.mouth + side_of(p, z), z)
    z = min(top * .76, d.hip + d.torso * .55)
    best = None
    for lean in np.linspace(.22, 1.05, 12):                       # the least bending that lets the palms reach
        for drop in np.linspace(0, .5 * d.leg, 6):
            a = d.lean + lean * (1 - d.lean * .6)
            sho = d.hip - drop + d.torso * .86 * math.cos(a)
            gap = abs(sho - z)
            if gap <= d.arm * .80:
                cost = lean + drop / d.leg
                if best is None or cost < best[0]:
                    best = (cost, Contact(float(lean), float(drop), d.torso * .86 * math.sin(a) + math.sqrt((d.arm * .89) ** 2 - gap ** 2) + d.limb + side_of(p, z), z))
    z = min(top, d.hip * .6)
    return best[1] if best else Contact(1.05, .5 * d.leg, d.torso * .8 + d.arm * .45 + d.limb + side_of(p, z), z)


def flight(dist: float) -> float:
    """Seconds a thrown object is in the air: longer throws are also thrown harder."""
    return max(.5, dist / (4.2 + .45 * dist))


def bend(d, dist: float, z: float) -> tuple[float, float]:
    """The smallest lean and crouch that bring the hands to a point `dist` ahead at height z."""
    best, close = None, None
    for lean in np.linspace(.15, 1.25, 12):
        for drop in np.linspace(0, .62 * d.leg, 8):
            a = d.lean + lean * (1 - d.lean * .6)
            gap = math.hypot(dist - d.torso * .86 * math.sin(a), d.hip - drop + d.torso * .86 * math.cos(a) - z)
            cost = lean + .8 * drop / max(d.leg, 1e-6)
            if gap <= d.arm * .98 and (best is None or cost < best[0]):
                best = (cost, float(lean), float(drop))
            if close is None or gap < close[0]:
                close = (gap, float(lean), float(drop))
    return (best or close)[1:]


@dataclass(frozen=True)
class Haul:
    """The timeline of one push or pull, in seconds from the start of the beat."""
    spot: tuple           # where the character stands to begin
    dir: tuple            # unit travel direction of the object
    c: Contact
    load: float           # object mass / strength
    t_walk: float
    t_grip: float         # hands are on
    t_move: float         # static friction breaks
    t_end: float          # the character stops
    total: float
    start: tuple
    dest: tuple           # where the object comes to rest
    push_to: tuple        # where the object is when the hands let go
    pull: bool
    tries: int = 1        # how often the weight is thrown in before it moves
    aside: float = 0.0    # how far to the side of the middle of the load this one stands, when several share the work
    helps: bool = False   # the load is moved by somebody else's haul; this one only adds hands and strength

    def progress(self, t):
        """Share of the hauled distance covered at time t: builds up from rest, so force comes before motion."""
        T = self.t_end - self.t_move
        u = np.clip((np.asarray(t, float) - self.t_move) / T, 0, 1)
        return u * u * (2.2 - 1.2 * u) if not self.pull else u * u * (3 - 2 * u)


def haul(d, ch, p, who, obj, dest, verb: str, speed: float, style: str, need: float | None = None) -> Haul:
    st, c = STYLES[style], contact(d, p)
    v = np.array(dest, float) - np.array(obj, float)
    D = float(np.linalg.norm(v))
    if D < .3:
        s = 1.0 if obj[0] >= who[0] else -1.0
        v, D = np.array([s, 0.0]) * (1.5 if verb == "push" else -1.5), 1.5
    n = v / D
    dest = np.array(obj, float) + n * D
    pull = verb == "pull"
    spot = np.array(obj, float) + n * c.off * (1 if pull else -1)
    load = float(np.clip(mass(p) / strength(ch), .02, 2.5))
    mu = st.roll if p.kind in ROUND else st.slide
    v_end = 1.2 * speed / (1 + .5 * load)
    coast = 0.0 if pull or load > 1.2 else min(.35 * D, v_end ** 2 / (2 * mu * G))
    hauled = D - coast
    walk = math.dist(who, spot) / speed + .25 if math.dist(who, spot) > .12 else 0.0
    # walking round the object rather than through it takes longer
    if walk and abs(float(np.dot(np.array(spot) - who, [-n[1], n[0]]))) < p.size and np.dot(np.array(who) - obj, spot - np.array(obj)) < 0:
        walk += 2.2 * p.size / speed
    grip = walk + .34
    tries = 2 if load > .45 else 1                                  # brace, then effort that does not move it yet
    move = grip + .34 * tries + min(1.3, .55 * load) * st.strain
    end = move + 1.2 * hauled / (speed / (1 + .5 * load))
    if need and need > end - walk:
        end = walk + need
    return Haul(tuple(spot), tuple(n), c, load, walk, grip, move, end, end + .60, tuple(obj), tuple(dest), tuple(np.array(obj) + n * hauled), pull, tries)


def share(crew: list[tuple], p, style: str = "cartoon") -> list[Haul]:
    """One load moved by several. crew: (haul, Dims, Character, start after the first one, speed, where they come from), the first one first.
    Everybody has a place and a grip of their own, one after the other; the load gives once, when all are on it, and all follow it together."""
    lead, st = crew[0][0], STYLES[style]
    n, side = np.array(lead.dir), np.array([-lead.dir[1], lead.dir[0]])
    ext = p.size * (2.0 if p.kind in ("log", "chest", "stick") else 1.0)
    load = 1 / sum(1 / h.load for h, *_ in crew)
    small = sorted(range(1, len(crew)), key=lambda i: crew[i][1].H)
    at = {0: 0.0, **{i: (-1 if q % 2 == 0 else 1) * (1 + q // 2) for q, i in enumerate(small)}}      # the smallest stands nearest to the audience, so nobody is hidden
    mid = (max(at.values()) + min(at.values())) / 2
    step = min(max(d.girth * 2.0 + d.limb for _, d, *_ in crew), 2 * ext / max(1, len(crew) - 1) + .30)
    out = []
    for i, (h, d, ch, late, speed, who) in enumerate(crew):
        aside = (at[i] - mid) * step
        h = replace(h, c=replace(h.c, off=h.c.off + (-1 if h.pull else 1) * slant(p) * aside))
        spot = np.array(h.start) + n * h.c.off * (1 if h.pull else -1) + side * aside
        far = math.dist(who, spot)
        walk = far / speed + .25 if far > .12 else 0.0
        out.append(replace(h, spot=tuple(spot), aside=aside, load=load, t_walk=walk, t_grip=walk + .34 + .16 * i, helps=i > 0, start=lead.start, dest=lead.dest, push_to=lead.push_to))
    tries = 2 if load > .30 else 1
    move = max(h.t_grip + c[3] for h, c in zip(out, crew)) + .34 * tries + min(1.3, .55 * load) * st.strain
    end = move + 1.2 * math.dist(lead.start, lead.push_to) / (min(c[4] for c in crew) / (1 + .5 * load))
    return [replace(h, t_move=move - c[3], t_end=end - c[3], total=end - c[3] + .60, tries=tries) for h, c in zip(out, crew)]


def coast(h: Haul, fps: float) -> np.ndarray:
    """Distance travelled after the hands let go, slowed by friction, frame by frame."""
    left = math.dist(h.push_to, h.dest)
    if left < 1e-3:
        return np.zeros(1)
    v0 = 2 * left / max(.25, 2 * left / 1.0 * .9)
    T = 2 * left / v0
    t = np.minimum(np.arange(int(T * fps) + 2) / fps, T)
    return v0 * t - .5 * v0 / T * t * t


def footprint(d, yaw: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Half the room a body takes along x and along y (depth), as it turns. Long animals need more than upright ones."""
    c, s = np.abs(np.cos(yaw)), np.abs(np.sin(yaw))
    long = {"quad": d.half + (d.neck + d.mouth) * .55, "snake": d.H * .42}.get(d.family, d.girth + d.torso * .7 * math.sin(d.lean))
    wide = d.girth * 1.15 + d.limb
    return np.maximum(long * c, wide * s) + d.limb, np.maximum(wide * c, long * s * .85) + d.limb


MOST_ASIDE = 2.4                                                 # m: nobody leaves the scene to make room


def crowding(tracks: dict, fix: dict, size: dict, fps: float, fixed: dict, free: dict | None) -> tuple[float, float]:
    """(how much all pairs together share one place, the deepest overlap in m)."""
    lost, worst, ids = 0.0, 0.0, list(tracks)
    for i, a in enumerate(ids):
        for b in ids[i + 1:]:
            v = np.abs(tracks[b] + fix[b] - tracks[a] - fix[a])
            gx, gy = size[a][0] + size[b][0] - v[:, 0], size[a][1] + size[b][1] - v[:, 1]
            deep = (gx > 0) & (gy > .01) & ~((free or {}).get(frozenset((a, b)), np.zeros(len(v), bool)))
            if a in fixed and b in fixed:
                deep &= fixed[a] * fixed[b] < 1
            if deep.any():
                worst = max(worst, float(gy[deep].max()))
                lost += float(gy[deep].max()) + .02 * float(deep.sum()) / fps
    return lost, worst


def separate(tracks: dict, size: dict, moving: dict, fps: float, fixed: dict | None = None, free: dict | None = None) -> dict[str, np.ndarray]:
    """Sideways offsets (n,2) in depth that keep standing or passing bodies, and pushed objects, from sharing one place.
    size: name -> (half x, half y); fixed: name -> (n,) 1 while that body must keep to its line (it is pushing something); free: pair -> frames in which the two belong together."""
    from .face import smooth
    ids, fixed = list(tracks), fixed or {}
    fix = {c: np.zeros_like(tracks[c]) for c in ids}
    still = {c for c in ids if c.startswith("load") and np.ptp(tracks[c], axis=0).max() < .1}      # an object that nobody pushes is only an obstacle
    chosen, best = {}, (math.inf, fix)
    for turn in range(30):
        lost, worst = crowding(tracks, fix, size, fps, fixed, free)
        far = max((float(np.abs(v).max()) for v in fix.values()), default=0.0)
        if lost + .03 * far < best[0]:                           # more rounds may make a crowd worse: the best one counts, not the last
            best = lost + .03 * far, {c: v.copy() for c, v in fix.items()}
        if worst < .02:
            break
        for i, a in enumerate(ids):
            for b in ids[i + 1:]:
                fa, fb = (fixed.get(q, np.zeros(len(tracks[q]))) for q in (a, b))
                v = tracks[b] + fix[b] - tracks[a] - fix[a]
                gx, gy = size[a][0] + size[b][0] - np.abs(v[:, 0]), size[a][1] + size[b][1] - np.abs(v[:, 1])
                deep = (gx > 0) & (gy > .01) & (fa * fb < 1) & ~(free or {}).get(frozenset((a, b)), np.zeros(len(tracks[a]), bool))
                if not deep.any():
                    continue
                edge = np.flatnonzero(np.diff(np.r_[0, deep.astype(int), 0]))
                meets = [[int(e0), int(e1)] for e0, e1 in zip(edge[::2], edge[1::2])]
                for q in range(len(meets) - 1, 0, -1):          # nobody steps aside, back and aside again: near meetings are one
                    if meets[q][0] - meets[q - 1][1] < 2.5 * fps:
                        meets[q - 1][1] = meets.pop(q)[1]
                object_ = "load" in (a[:4], b[:4])
                for s0, s1 in meets:                            # each meeting: whoever is further back gives way backwards
                    side = np.sign(np.median((tracks[b] - tracks[a])[deep, 1] if object_ else v[s0:s1, 1])) or 1.0
                    ga, gb = fa[s0:s1].max() > 0, fb[s0:s1].max() > 0
                    near = abs(np.median((tracks[b] - tracks[a])[s0:s1, 1])) < .65 * (size[a][1] + size[b][1])[s0:s1].min()
                    room = 0.0
                    if near and ga != gb and not {a, b} & still:
                        room = .30 * float(np.median(size[b if ga else a][1]))      # they face the audience, so the head reaches further forward than the hips
                        side = 1.0 if ga else -1.0               # on nearly the same line: whoever makes room for work goes behind it, not between it and the audience
                    past = chosen.setdefault((a, b), [])         # a side once taken is kept, or somebody between two others is sent to and fro
                    side = next((q for e0, e1, q in past if e0 < s1 and s0 < e1), side)
                    past.append((s0, s1, side))
                    m = int(.9 * fps)
                    w = np.zeros(len(v))
                    need = gy + room + np.abs(v[:, 1]) - side * v[:, 1]
                    w[s0:s1] = np.where(deep[s0:s1], np.maximum(0, need[s0:s1]), 0)
                    w[s0:s1] = np.minimum(np.maximum.accumulate(w[s0:s1]), np.maximum.accumulate(w[s0:s1][::-1])[::-1])
                    peak = np.array([w[max(0, k - m):k + m + 1].max() for k in range(len(w))]) if s1 - s0 < len(w) else w
                    q = np.minimum(2.2, smooth(peak[:, None], fps * .50)[:, 0])
                    base = .5 if moving[a] == moving[b] else .8 if moving[a] else .2
                    wa = np.where(fa > 0, 0, np.where(fb > 0, 1, base))
                    wa = smooth(wa.astype(float)[:, None], fps * .35)[:, 0]
                    fix[a][:, 1] -= side * q * wa
                    fix[b][:, 1] += side * q * (1 - wa)
        fix = {c: np.clip(v, -MOST_ASIDE, MOST_ASIDE) for c, v in fix.items()}
    return best[1]
