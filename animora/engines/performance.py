"""Bakes a scene into per-frame skeletons, faces and props. Both renderers and the QA engine read this bake."""
from __future__ import annotations
import json, math, zlib
from dataclasses import dataclass, field
from pathlib import Path
import numpy as np
from ..schemas import Character, Scene
from . import cloth, contact, handshape, quadruped, serpent
from .face import FI, face_tracks, smooth
from .gestures import POSTURE, REST, RESTS, gesture
from .locomotion import CAMERA_YAW, Body, cheat, ss, same_side, wrap
from .physics import effort, footprint, separate
from .schedule import DUR, TRAVEL, Marks, Timed, parse_xy, partner, schedule, step_to, touch
from .skeleton import J, JOINTS, LOG, LOG_TURN, Dims, ik, unit
from .rigs import manner, spec

GESTURES = {"wave", "point", "shrug", "laugh", "gasp", "cheer", "facepalm", "nod", "shake_head", "dance",
            "roar", "punch", "dodge", "hug", "high_five", "sniff", "cry", "eat", "sneak", "stumble"}
BODY = {"biped": Body, "quad": quadruped.QuadBody, "snake": serpent.SnakeBody}


@dataclass
class Actor:
    joints: np.ndarray            # n, 16, 3
    head: np.ndarray              # n, 3: world yaw, pitch, roll
    yaw: np.ndarray
    face: np.ndarray              # n, len(FACE_KEYS)
    squash: np.ndarray            # n: vertical scale, 1 = rest
    drag: np.ndarray              # n, 3: lag vector for ears, tail and scarf
    foot_pitch: np.ndarray        # n, 2
    planted: np.ndarray           # n, 2
    reach_error: np.ndarray       # n: how far hands are from what they should hold
    x_spine: np.ndarray = None    # the joints only some rigs have: spine, all four legs, neck, tail and wings
    x_legs: np.ndarray = None
    x_neckline: np.ndarray = None
    x_tail: np.ndarray = None
    x_wings: np.ndarray = None
    x_cloth: np.ndarray = None    # rings of a skirt, from the hips to the hem
    x_grip: np.ndarray = None     # n, 2, 4: how far each hand is open, carrying, closed or flat against something (handshape.py)
    x_hold: np.ndarray = None     # n, 2, 3: the middle of what the hand is busy with
    x_ears: np.ndarray = None     # n, 3: lag of the ears, when this character's ears have a timing of their own
    x_mane: np.ndarray = None     # n, 3: lag of a mane: heavier than ears, it arrives late and settles late
    x_press: np.ndarray = None    # n, 7: where a face is pressed against a load, which way, and how firmly


@dataclass
class Bake:
    fps: float
    n: int
    actors: dict[str, Actor]
    props: dict[str, dict]        # pos (n,3), roll (n), axis (n), held
    events: list[dict]
    timed: list[Timed] = field(default_factory=list)
    sizes: dict[str, float] = field(default_factory=dict)      # radius of every object
    contacts: list[dict] = field(default_factory=list)         # planned touches between two people, and how close they came
    logs: set[str] = field(default_factory=set)                # objects that are much longer than they are thick
    boxes: set[str] = field(default_factory=set)               # objects with flat sides

    def body_of(self, pid: str, k: int) -> np.ndarray:
        """Points through the middle of an object: one for a round thing, a row from end to end for a log."""
        at = np.asarray(self.props[pid]["pos"][k], float)
        if pid not in self.logs:
            return at[None]
        q = float(self.props[pid]["axis"][k]) + LOG_TURN
        return at + np.outer(np.linspace(-1, 1, 7) * LOG * self.sizes.get(pid, .15), [-math.sin(q), math.cos(q), 0])

    def save(self, path: Path) -> None:
        arr = {f"a|{c}|{k}": v for c, a in self.actors.items() for k, v in vars(a).items() if v is not None}
        arr |= {f"p|{p}|{k}": v for p, d in self.props.items() for k, v in d.items()}
        np.savez_compressed(path, meta=json.dumps({"fps": self.fps, "n": self.n, "events": self.events}), **arr)

    @staticmethod
    def load(path: Path) -> "Bake":
        z = np.load(path, allow_pickle=False)
        m = json.loads(str(z["meta"]))
        ac, pr = {}, {}
        for k in z.files:
            if k != "meta":
                kind, who, name = k.split("|")
                (ac if kind == "a" else pr).setdefault(who, {})[name] = z[k]
        return Bake(m["fps"], m["n"], {c: Actor(**v) for c, v in ac.items()}, pr, m["events"])


def _bodies(scene, chars, timed, n, fps, physics="cartoon"):
    marks = Marks(scene, chars, physics)
    bodies: dict[str, Body] = {}
    centre = np.mean([marks.pos[c] for c in chars], axis=0)
    for c, ch in chars.items():
        p = np.array(marks.pos[c], float)
        others = [np.array(marks.pos[o]) for o in chars if o != c]
        to = (min(others, key=lambda q: np.linalg.norm(q - p)) if others else centre) - p
        yaw = cheat(math.atan2(to[1], to[0])) if others else CAMERA_YAW
        d = Dims(ch)
        bodies[c] = BODY[d.family](n, fps, d, p, yaw, ch.motion)
        bodies[c].cid = zlib.crc32(c.encode())
    busy = {c: 0.0 for c in chars}

    def yaw_to(who, target, t):
        xy = parse_xy(target) or marks.pos.get(target)
        if target in bodies:
            xy = tuple(bodies[target].root[bodies[target].i(t)])
        if xy is None:
            return None
        d = np.array(xy) - bodies[who].root[bodies[who].i(t)]
        return math.atan2(d[1], d[0]) if np.hypot(*d) > .05 else None

    def blocks(who, t):
        k = bodies[who].i(t)
        me = bodies[who].d
        out = []
        for c, o in bodies.items():
            if c != who:
                fx, fy = footprint(o.d, o.yaw[k:k + 1])
                out.append((o.root[k], float(fy[0]) + me.girth * 1.2 + me.limb, float(fx[0]) + me.half))
        return out

    for x in timed:
        b, who = x.beat, x.beat.character
        if b.kind == "pause" or not who:
            continue
        body = bodies[who]
        near = min((c for c in chars if c != who), key=lambda c: math.dist(marks.pos[c], marks.pos[who]), default=None)
        if b.kind == "line":
            y = yaw_to(who, near, x.t0) if near else CAMERA_YAW
            if x.t0 >= busy[who] - .01 and y is not None and abs(wrap(cheat(y) - body.yaw[body.i(x.t0)])) > .7:
                body.turn(x.t0, cheat(y))
            continue
        v = b.verb
        if v in ("push", "pull") and x.haul:
            h = x.haul
            heading = math.atan2(h.dir[1], h.dir[0]) + (math.pi if h.pull else 0)
            if h.t_walk:
                t_w, load = x.t0, [(np.array(h.start), body.d.girth + marks.props[x.prop].size + .1, marks.props[x.prop].size)]
                if h.pull and body.d.family == "snake":
                    via = tuple(np.array(h.spot) + np.array(h.dir) * body.d.length * .7)
                    w = math.dist(marks.pos[who], via)
                    t_w += h.t_walk * w / (w + body.d.length * .7)
                    body.travel(x.t0, t_w, via, "walk", None, blocks(who, x.t0) + load)
                    load = []
                body.travel(t_w, x.t0 + h.t_walk, h.spot, "walk", heading, blocks(who, x.t0) + load)
            else:
                body.turn(x.t0, heading, .3)
            off = h.c.off * (1 if h.pull else -1)
            end = (h.push_to[0] + h.dir[0] * off - h.dir[1] * h.aside, h.push_to[1] + h.dir[1] * off + h.dir[0] * h.aside)
            t1 = x.t0 + h.t_move
            body.haul(t1, x.t0 + h.t_end, end, heading, lambda t: h.progress(t - x.t0))
            ka, kb = body.i(x.t0 + h.t_walk), body.i(x.t1)
            sink = 2 * min(.45 * body.d.leg, max(0.0, body.d.foot + body.d.leg - body.d.girth * 1.12)) / max(body.d.half, .1)      # how far the shoulders can go down before the chest is on the ground
            ex, efforts = min(1.3, body.style.exaggeration), effort(h, np.arange(n) / fps - x.t0)
            for k in range(ka, kb):                              # brace, strain, lean into it, straighten up
                t = k / fps - x.t0
                w = float(ss((t - h.t_walk) / .32) * ss((h.total - t) / .40))
                try_ = np.clip((t - h.t_grip) / max(.1, h.t_move - h.t_grip), 0, 1)
                e = float(efforts[k])                            # gathers itself and throws its weight in, once or twice, before the load gives
                heave = (.85 if body.legs == 4 else .16) * e + .012 * min(1.5, h.load) * math.sin(t * 38) * (0 < try_ < 1)
                gone = np.clip((t - h.t_end) / .42, 0, 1)                                # the resistance is suddenly gone: a lurch, then upright
                heave += .10 * math.sin(math.pi * min(1, gone * 1.6)) * min(1, h.load + .4)
                body.lean[k] = body.lean[k] * (1 - w) + (h.c.lean * (1 if not h.pull else .55 if body.d.hands != "mouth" else -.3) + heave * (-1 if h.pull else 1)) * w
                late = -math.sin(math.pi * np.clip((t - h.t_move) / .8, 0, 1)) * min(1, h.load + .3)      # the load breaks loose and is off; the body follows one step late
                if body.legs == 4:                               # hind feet stay where they are: the back rounds as it gathers, the shoulders sink and drive
                    body.root[k] += np.array(h.dir) * min(body.d.half, .55 * body.d.leg) * ((.30 * min(0, e) + .14 * max(0, e) + .12 * late) * (-1 if h.pull else 1)) * w * (.6 + .4 * ex)
                    body.rear[k] -= sink * (.35 + .65 * max(0, e)) * w * (1 - .7 * gone) * min(1, .5 + h.load) * (0 if h.pull else 1)
                    body.drop[k] += (h.c.drop * .3 + body.d.leg * (.10 * max(0, -e) - .10 * max(0, e))) * w
                else:                                            # knees and elbows bend, then the legs straighten and drive
                    body.drop[k] += min(max(h.c.drop, .46 * body.d.leg), h.c.drop + body.d.leg * (.14 * max(0, -e) - .03 * max(0, e))) * w
                    if body.d.hands == "hands" and not h.pull:
                        body.root[k] += np.array(h.dir) * body.d.arm * (.20 * max(0, -e) * w)
            marks.settle(who, x.prop, h)
            busy[who] = max(busy[who], x.t1)
            continue
        if x.way:                                                # a chase: both paths were planned together
            back = yaw_to(who, near, x.t1) if x.led else None
            body.travel(x.t0, x.t1, x.way[-1], "run", None if back is None else cheat(back, .30), way=x.way)
            marks.pos[who], marks.way[who] = x.way[-1], x.way
        elif v in TRAVEL:
            to = marks.resolve(who, b.target)
            end = None
            if b.target in marks.pos:
                q = np.array(marks.pos[b.target]) - np.array(to)
                end = cheat(math.atan2(q[1], q[0]), .30 if b.target in chars else .12, 1.0 if b.target in chars else 1.5)
            body.travel(x.t0, x.t1, to, "run" if v in ("run", "chase") else "walk", end, blocks(who, (x.t0 + x.t1) / 2))
            if v == "sneak":
                k0, k1 = body.i(x.t0), body.i(x.t1)
                w = ss(np.arange(k1 - k0) / (.25 * fps)) * ss(np.arange(k1 - k0)[::-1] / (.3 * fps))
                body.drop[k0:k1] += .20 * body.d.leg * w + (.10 * body.d.H * w if body.d.family == "snake" else 0)
                body.lean[k0:k1] += .22 * w
                body.reachup[k0:k1] -= .5 * w
            marks.pos[who] = to
        elif v == "jump":
            to = parse_xy(b.target)
            body.jump(x.t0, x.t1, to)
            marks.pos[who] = to or marks.pos[who]
        elif v == "fall":
            to = parse_xy(b.target)
            body.fall(x.t0, x.t1, to)
            marks.pos[who] = tuple(body.root[-1])
        elif v == "sit":
            body.sit(x.t0, x.t1)
        elif v == "stand":
            body.stand_up(x.t0, x.t1 - x.t0)
        elif v == "climb":
            xy = parse_xy(b.target)
            body.climb(x.t0, x.t1, xy[1] if xy else .5)
        elif v == "stumble":
            to = parse_xy(b.target)
            if to:
                body.turn(x.t0 - .2, cheat(math.atan2(to[1] - body.root[body.i(x.t0), 1], to[0] - body.root[body.i(x.t0), 0]), .1, 1.6), .2)
            body.stumble(x.t0, x.t1)
            marks.pos[who] = tuple(body.root[-1])
        elif v == "fly":
            to = parse_xy(b.target) or (marks.resolve(who, b.target) if b.target in marks.pos else None)
            body.fly(x.t0, x.t1, to, .8 if body.d.spec.wings else .45)
            marks.pos[who] = to or marks.pos[who]
        elif v == "dodge":
            to = parse_xy(b.target)
            side = np.array(to) - np.array(marks.pos[who]) if to else np.array([0, .55 * body.d.H])
            body.hop(x.t0, x.t1, side, 1.0)
            marks.pos[who] = tuple(body.root[-1])
        elif v in ("hug", "high_five", "punch", "give") and partner(b, chars):
            mate = partner(b, chars)
            near = touch(marks, b)
            gap = math.dist(marks.pos[who], marks.pos[mate])
            y = yaw_to(who, mate, x.t0)
            if gap > near + .05:
                to = step_to(marks, b, near)
                t1 = x.t1 - (b.duration or DUR[v])
                body.travel(x.t0, t1, to, "walk", cheat(y, .12, 1.4))
                marks.pos[who] = to
            else:
                body.turn(x.t0, cheat(y, .12, 1.4), .25)
            if v == "punch":
                bodies[mate].knock(x.t1 - .50, float(np.sign(np.cos(y)) or 1) * .20 * body.style.weight / bodies[mate].style.weight)
                body.event(x.t1 - .50, "punch", 1.0)
                body.event(x.t1 - .72, "swish", .8)
            elif v == "high_five":
                body.event(x.t1 - .62, "clap", 1.0)
            elif v == "hug":
                body.event(x.t1 - 1.9, "swish", .5)
                back, o = yaw_to(mate, who, x.t1 - (b.duration or DUR[v]) - .05), bodies[mate]
                if back is not None:
                    o.turn(x.t1 - (b.duration or DUR[v]) - .05, cheat(back, .12, 1.4), .3)
        elif v == "roar":
            if body.legs == 4:
                body.reachup[body.i(x.t0):body.i(x.t1)] += .5 * np.sin(np.pi * np.linspace(0, 1, body.i(x.t1) - body.i(x.t0))) ** .5
            body.event(x.t0 + .38, "roar", 1.0)
        elif v in ("turn", "look", "point", "grab", "throw", "give", "sniff", "eat") and b.target:
            y = yaw_to(who, b.target, x.t0)
            if y is not None and v != "look":
                body.turn(x.t0, cheat(y, .30))
        elif v == "cheer":
            for q in range(2):
                body.squash.append((x.t0 + .25 + q * .55, -.10))
        marks.handle(b)
        busy[who] = max(busy[who], x.t1)
        if v in ("laugh", "gasp"):
            body.event(x.t0 + .1, v)
        if v in ("wave", "cheer", "point", "facepalm"):
            body.event(x.t0 + .12, "swish", .4)
    return bodies


def _squash(body: Body, n: int, fps: float, bounce: float) -> np.ndarray:
    t = np.arange(n) / fps
    s = np.ones(n)
    for t0, k in body.squash:
        q = t - t0
        s += np.where(q >= -.04, k * bounce * np.exp(-6.5 * np.maximum(q, 0)) * np.cos(2 * np.pi * 2.7 * np.maximum(q, 0)), 0)
    return np.clip(s, .62, 1.3)


def _spring(x: np.ndarray, fps: float, freq: float = 2.4, zeta: float = .32) -> np.ndarray:
    """Damped spring following x; the return value is the lag (follow-through)."""
    w, sub = 2 * math.pi * freq, 4
    y, v, out = x[0].copy(), np.zeros(3), np.zeros_like(x)
    for i in range(len(x)):
        for _ in range(sub):
            v += (w * w * (x[i] - y) - 2 * zeta * w * v) / (fps * sub)
            y += v / (fps * sub)
        out[i] = y - x[i]
    return out


def keep_apart(bodies, timed, scene, chars, n, fps) -> None:
    """Moves whole paths aside in depth, feet included, wherever two bodies or a pushed object would share one place."""
    busy = {c: np.zeros(n) for c in bodies}
    tracks, size = {c: b.root for c, b in bodies.items()}, {c: footprint(b.d, b.yaw) for c, b in bodies.items()}
    moving = {c: bool((b.moving > 0).any()) for c, b in bodies.items()}
    free = {}
    for x in timed:
        who, other = x.beat.character, x.beat.target
        k = slice(int(x.t0 * fps), int(x.t1 * fps) + 1)
        if x.haul:                                               # whoever pushes keeps to the line, and so does the load
            busy[who][max(0, k.start - int(.5 * fps)):k.stop] = 1      # back on the line before the push starts
        elif x.beat.verb == "fall":                              # nobody who tumbles can step aside: the others do
            busy[who][k] = 1
        elif x.beat.verb == "hug" and other in bodies:           # they stay close until one of them moves on
            z = next((y.t0 for y in timed if y.t0 >= x.t1 - .01 and y.beat.character in (who, other) and (y.beat.verb in TRAVEL or y.haul)), n / fps)
            m = free.setdefault(frozenset((who, other)), np.zeros(n, bool))
            m[max(0, int((x.t1 - (x.beat.duration or DUR["hug"]) - .5) * fps)):int(z * fps) + 1] = True
        elif x.beat.verb in ("high_five", "punch", "fight") and other in bodies:
            for c in (who, other):
                size[c][1][k] *= .3
    for p in scene.props:                                        # big objects are in the way all the time, not only while they move
        pushed = [x for x in timed if x.haul and x.prop == p.id]
        lead = [x for x in pushed if not x.haul.helps]
        if p.held_by or p.size < .19 and not pushed:
            continue
        q, name, t = np.tile(np.array(p.at if p.at else (0.0, -.2), float), (n, 1)), f"load {p.id}", np.arange(n) / fps
        for x in lead:
            a = int(x.t0 * fps)
            q[a:] = (np.array(x.haul.start) + (np.array(x.haul.push_to) - np.array(x.haul.start)) * np.clip(x.haul.progress(t - x.t0), 0, 1)[:, None])[a:]
        tracks[name], size[name], moving[name], busy[name] = q, (np.full(n, p.size), np.full(n, p.size + .05)), False, np.ones(n)
        for x in timed:                                          # whoever uses it may be close to it, from the approach until just after
            if x in pushed or x.beat.target == p.id:
                m = free.setdefault(frozenset((name, x.beat.character)), np.zeros(n, bool))
                m[max(0, int((x.t0 - .8) * fps)):int((x.t1 + 1.2) * fps)] = True
    nudge = separate(tracks, size, moving, fps, busy, free)
    for c, b in bodies.items():
        b.shift(nudge[c])


def bake(scene: Scene, chars: dict[str, Character], lines: dict[str, dict], fps: float, physics: str = "cartoon") -> Bake:
    """lines: beat id -> {dur, cues [(t0,t1,viseme)], env (100 Hz loudness 0..1)}"""
    from .props_track import attach_mouths, prop_tracks          # split out to keep files small
    timed, total = schedule(scene, chars, {k: v["dur"] for k, v in lines.items()}, physics)
    n = int(math.ceil(total * fps))
    bodies = _bodies(scene, chars, timed, n, fps, physics)
    keep_apart(bodies, timed, scene, chars, n, fps)
    tt = np.arange(n) / fps
    energy = {c: np.zeros(n) for c in chars}
    speaking = np.full(n, None, dtype=object)
    cues = {c: [] for c in chars}
    emo = {c: [] for c in chars}
    for x in timed:
        b = x.beat
        if b.kind == "line":
            L = lines.get(b.id, {})
            e = np.asarray(L.get("env", []), float)
            k0, k1 = int(x.t0 * fps), min(n, int(x.t1 * fps))
            if len(e):
                energy[b.character][k0:k1] = np.interp(tt[k0:k1] - x.t0, np.arange(len(e)) / 100, e, right=0)
            speaking[k0:k1] = b.character
            cues[b.character] += [(x.t0 + a, x.t0 + z, v) for a, z, v in L.get("cues", [])]
        if b.character and (b.kind == "line" or b.emotion != "neutral"):
            nxt = next((y.t0 for y in timed if y.beat.character == b.character and y.t0 > x.t0 and (y.beat.kind == "line" or y.beat.emotion != "neutral")), total)
            emo[b.character].append((x.t0 - .08 if x.t0 > .1 else 0, min(nxt, x.t1 + 1.2), b.emotion))
    prop, reach, prop_events, impulses = prop_tracks(scene, chars, bodies, timed, n, fps, physics)
    for c, t, k in impulses:
        bodies[c].squash.append((t, k))
    sizes = {p.id: p.size for p in scene.props}
    contacts = contact.embrace(timed, bodies, prop, reach, sizes, fps, n)
    actors, events = {}, list(prop_events)
    head_pos = {c: np.c_[b.root, np.full(n, b.d.H - b.d.head)] for c, b in bodies.items()}
    rooms = {c: max(b.d.head * 1.15, b.d.girth, b.d.space * .8) for c, b in bodies.items()}
    for c, ch in chars.items():
        actors[c] = _actor(c, ch, chars, bodies[c], timed, n, fps, energy[c], speaking, cues[c], emo[c], prop, reach.get(c, []), head_pos, rooms)
        events += [{**e, "who": c} for e in bodies[c].events]
    attach_mouths(prop, actors, bodies, scene, fps)
    touching = {c: (int(x.t0 * fps), int(x.t1 * fps) + 1) for x in timed if x.beat.verb in ("hug", "high_five", "punch") for c in (x.beat.character, x.beat.target if x.beat.verb == "hug" else None) if c}
    for _ in range(3):
        clear_hands(actors, chars, fps, touching)
    contact.gaps(contacts, actors, {c: b.d for c, b in bodies.items()})
    events.sort(key=lambda e: e["t"])
    return Bake(fps, n, actors, {k: {q: v[q] for q in ("pos", "roll", "axis", "held", "gone", "by")} for k, v in prop.items()}, events, timed, sizes, contacts, {p.id for p in scene.props if p.kind == "log"}, {p.id for p in scene.props if p.kind in ("box", "chest")})


def clear_hands(actors: dict[str, Actor], chars, fps: float, touching: dict = {}) -> None:
    """Keeps gesturing hands out of other characters' heads and bodies."""
    for c, a in actors.items():
        d = Dims(chars[c])
        if d.family != "biped":
            continue
        for o, b in actors.items():
            q = Dims(chars[o])
            if o == c or q.family != "biped":
                continue
            for nm in "lr":
                hand, sho = J[nm + "_hand"], J[nm + "_sho"]
                fix = np.zeros((len(a.joints), 3))
                chest = (b.joints[:, J["hips"]] + b.joints[:, J["neck"]]) / 2
                for centre, r in ((b.joints[:, J["head"]], q.head * 1.12 + d.limb * 1.6), (chest, q.girth * 1.1 + d.limb * 1.6)):
                    v = a.joints[:, hand] - centre
                    gap = np.linalg.norm(v, axis=1)
                    deep = np.maximum(0, r - gap)
                    # out toward the hand's own shoulder, a little down: never across the other face
                    home = a.joints[:, sho] - centre
                    home = home / np.maximum(1e-6, np.linalg.norm(home, axis=1))[:, None]
                    fix += (home * r * 1.05 - v) * np.clip(deep / (r * .25), 0, 1)[:, None]
                if c in touching:
                    fix[touching[c][0]:touching[c][1]] = 0
                if not np.abs(fix).any():
                    continue
                fix = smooth(fix, fps * .10) * 1.25
                for k in np.where(np.linalg.norm(fix, axis=1) > 1e-3)[0]:
                    y = a.yaw[k]
                    fwd, left = np.array([math.cos(y), math.sin(y), 0]), np.array([-math.sin(y), math.cos(y), 0])
                    elbow, end = ik(a.joints[k, sho], a.joints[k, hand] + fix[k], d.arm * .5, d.arm * .5, -fwd * .7 + left * (1 if nm == "l" else -1) * .6 - np.array([0, 0, .4]))
                    a.joints[k, J[nm + "_elb"]], a.joints[k, hand] = elbow, end


def _gaze(c, body, timed, n, fps, speaking, prop, head_pos, heads):
    """What each frame's eyes are on: airborne things first, then whoever is speaking, then the nearest friend."""
    others = [o for o in head_pos if o != c]
    target = np.zeros((n, 3))
    look = {}
    for x in timed:
        if x.beat.character == c and x.beat.kind == "action" and x.beat.target and x.beat.verb in ("look", "point", "grab", "run", "walk", "turn", "chase", "sneak", "sniff", "punch", "hug", "high_five", "throw", "give", "push", "pull", "roar", "eat"):
            for k in range(int(x.t0 * fps), min(n, int(x.t1 * fps))):
                look[k] = x.beat.target if not x.way or not x.led else np.array([*body.root[min(n - 1, k + int(.4 * fps))], body.d.H * .8])      # runs with the eyes on the way ahead
    flying = [p for p in prop.values()]
    for k in range(n):
        got = None
        for p in flying:
            if p["free"][k]:
                got = p["pos"][k]
        if got is None and isinstance(look.get(k), np.ndarray):
            got = look[k]
        if got is None and look.get(k) is not None:
            q = look[k]
            xy = parse_xy(q)
            got = prop[q]["pos"][k] if q in prop else head_pos[q][k] if q in head_pos else np.array([*xy, body.d.H * .6]) if xy else None
        if got is None and speaking[k] and speaking[k] != c:
            got = head_pos[speaking[k]][k]
        if got is None and others:
            got = head_pos[min(others, key=lambda o: np.linalg.norm(head_pos[o][k] - heads[k]))][k]
        if got is None:
            got = heads[k] + np.array([math.cos(body.yaw[k]), math.sin(body.yaw[k]) - .4, 0])
        target[k] = got
    d = target - heads
    yaw = np.unwrap(np.arctan2(d[:, 1], d[:, 0]))
    pitch = -np.arctan2(d[:, 2], np.maximum(.15, np.hypot(d[:, 0], d[:, 1])))
    return yaw, pitch


def late(x: np.ndarray, sec: float, fps: float) -> np.ndarray:
    """The same movement, arriving a little later."""
    k = np.arange(len(x))
    return np.interp(k - sec * fps, k, x)


def temper(ch) -> tuple[float, float]:
    """(seconds between small movements, size): heavy and calm bodies move seldom and slowly, light and bouncy ones often."""
    st = ch.motion
    pace = float(np.clip(2.6 * st.weight ** .8 / (.45 + .55 * st.bounce), 1.5, 5.5))
    return pace, float(np.clip(.75 + .25 * st.exaggeration, .6, 1.3))


def listen(c, body, timed, n, fps, ex, calm, A, H, pace=2.6) -> None:
    """What people do while others act: they take a line in, answer it with the body, shift their weight, tilt the head. Never the same twice."""
    own = np.zeros(n)
    for x in timed:
        if x.beat.character == c:
            own[max(0, int((x.t0 - .15) * fps)):int((x.t1 + .1) * fps)] = 1
    free = calm * (1 - smooth(own[:, None], fps * .12)[:, 0]) * (body.lying < .02) * (1 - .6 * body.sitting)
    rng = np.random.default_rng(zlib.crc32(c.encode()))
    todo = []
    for x in timed:                                              # reactions belong to what was just said or done
        b = x.beat
        if b.character in (None, c) or b.kind == "pause":
            continue
        lag = rng.uniform(.12, .40)
        if b.emotion in ("angry", "afraid") or b.verb in ("roar", "fall", "punch"):
            todo.append((x.t0 + lag, .9, "flinch"))
        elif b.emotion in ("laughing", "excited", "happy"):
            todo.append((x.t0 + lag, 1.0, "bob"))
        elif b.emotion in ("sad", "sarcastic", "confused", "surprised"):
            todo.append((x.t0 + lag, 1.6, "tilt"))
        if b.kind == "line" and x.t1 - x.t0 > 1.3:
            todo.append((x.t1 - rng.uniform(.1, .5), .8, rng.choice(["nod", "tilt"])))
        if b.kind == "line":                                     # a long line is followed on the way: one answer of the head for every thought, still in between
            todo += [(x.t0 + 1.7 + 2.3 * k + rng.uniform(-.25, .25), .9, "nod" if k % 2 == 0 else "tilt") for k in range(int((x.t1 - x.t0 - 1.9) / 2.3))]
    s = np.arange(n) / fps
    t, foot = rng.uniform(.4, 1.0) * pace * .5, rng.choice([-1.0, 1.0])
    rest_on = np.zeros(n)
    while t < n / fps:                                           # in between: the weight goes to one foot and stays there; the pose is held until the next change
        if all(abs(t - q[0]) > .8 for q in todo):
            foot = -foot
            m = .28 + .10 * pace
            rest_on += (foot * rng.uniform(.030, .055) - (rest_on[min(n - 1, int(t * fps))])) * ss((s - t) / m)
            A["drop"] += .016 * H * np.sin(np.pi * np.clip((s - t) / m, 0, 1)) * calm
            if rng.random() < .35:
                todo.append((t + .15, rng.uniform(1.0, 1.6), rng.choice(["tilt", "lookaway"])))
        t += rng.uniform(.75, 1.35) * pace
    A["side"] += rest_on * calm
    A["hr"] -= rest_on * calm * .5
    for t0, dur, what in todo:
        u = np.clip((s - t0) / dur, 0, 1)
        w = np.sin(np.pi * np.clip(u * 1.25, 0, 1) ** .7) ** 1 * free * ex * rng.uniform(.75, 1.2)
        way = rng.choice([-1, 1])
        if what == "flinch":
            A["lean"] -= .13 * w
            A["hp"] -= .10 * w
            A["drop"] += .035 * H * w
        elif what == "bob":
            A["drop"] += .022 * H * w * (1 - np.cos(u * 4 * np.pi)) * .6
            A["wag"] += .4 * w
        elif what == "nod":
            A["hp"] += .16 * w * np.abs(np.sin(u * 2 * np.pi))
            A["lean"] += .03 * w
        elif what == "tilt":
            A["hr"] += .17 * way * w
            A["lean"] += .035 * w
        elif what == "lookaway":
            A["hy"] += .42 * way * w
            A["side"] += .02 * way * w
        elif what == "shift":
            A["side"] += .075 * way * w
            A["drop"] += .012 * H * w
        else:
            A["drop"] += .028 * H * w
            A["lean"] += .05 * w


def _actor(c, ch, chars, body, timed, n, fps, energy, speaking, cues, emo, prop, reach, head_pos, rooms) -> Actor:
    d, st = body.d, ch.motion
    t = np.arange(n) / fps
    phase = (zlib.crc32(c.encode()) % 628) / 100
    ex = st.exaggeration
    rest = RESTS.get(ch.appearance.rig, REST)
    hand = np.tile(np.array([rest, rest]), (n, 1, 1))
    rear, paw = np.zeros(n), np.zeros(n)
    wag, mood = np.full(n, .06), np.zeros(n)
    lean, side, drop, twist = body.lean.copy(), body.side.copy(), body.drop.copy(), body.twist.copy()
    hp, hy, hr = np.zeros(n), np.zeros(n), np.zeros(n)
    att = np.zeros((n, 3))
    for a, z, e in emo:
        k = slice(int(max(0, a) * fps), int(z * fps) + 1)
        att[k] = POSTURE[e]
        wag[k] = {"happy": .75, "excited": 1.0, "laughing": .8, "angry": .30}.get(e, .06)
        mood[k] = {"happy": .5, "excited": .8, "surprised": .7, "angry": .25, "sad": -.8, "afraid": -1.0}.get(e, 0)
    att = smooth(att, fps * .09) * ex
    wag, mood = (smooth(v[:, None], fps * .15)[:, 0] for v in (wag, mood))
    lean, hp, drop = lean + att[:, 0], hp + att[:, 1], drop + att[:, 2] * d.H
    # breathing and weight shift, only when standing
    calm = 1 - np.clip(smooth((body.moving > 0).astype(float)[:, None], fps * .08)[:, 0], 0, 1)
    breath = np.sin(t * 2 * np.pi * .32 + phase)
    lean += .012 * breath * calm
    drop += (.004 + .004 * breath) * d.H * calm
    holds, soft = [], []
    for q, x in enumerate(timed):
        b = x.beat
        if b.character != c and not (b.verb == "hug" and b.target == c):
            continue
        k0, k1 = body.i(x.t0 if b.character == c else max(x.t0, x.t1 - (b.duration or DUR["hug"])) + .16), body.i(x.t1)
        verb = b.verb if b.kind == "action" else "talk" if b.kind == "line" else None
        if verb == "roar":
            holds.append((x.t0 + .34, x.t1 - .25, "D"))
        elif verb == "cry":
            holds += [(q, q + .30, "E") for q in np.arange(x.t0 + .2, x.t1 - .4, .52)]
        elif verb == "eat":
            holds += [(q, q + .13, "C") for q in np.arange(x.t0 + .45 * (x.t1 - x.t0), x.t1 - .1, .27)]
        elif verb == "bite":
            holds.append((x.t0, x.t1, "D"))
        if verb not in GESTURES and verb != "talk":
            continue
        if verb == "laugh":
            holds += [(x.t0 + .12 + i * .16, x.t0 + .12 + i * .16 + .1, "D") for i in range(int((x.t1 - x.t0 - .3) / .16))]
        if verb == "hug":
            soft.append((x.t1 - (b.duration or DUR["hug"]) + .55, x.t1 - .30))
        if verb == "gasp":
            holds.append((x.t0 + .08, x.t1 - .15, "E"))
        for k in range(k0, k1):
            if verb == "talk" and body.moving[k] == 2:
                continue
            u = (k - k0) / max(1, k1 - k0)
            g = gesture(verb, u, t[k] - x.t0, ex, q % 2, energy[k], b.emotion)
            w = g["w"]
            if d.family != "biped":                          # other bodies act with a paw, the front end or the tail tip
                if verb in ("wave", "point", "facepalm", "high_five", "punch"):
                    paw[k] = max(paw[k], w)
                rear[k] += max(-.4, w) * {"cheer": .75, "gasp": .22, "punch": .28, "roar": .10, "dance": .16 + .16 * math.sin(t[k] * 9), "hug": .30, "high_five": .35}.get(verb, 0)
            for h, key in ((0, "l"), (1, "r")):
                if g[key]:
                    hand[k, h] = hand[k, h] * (1 - w) + np.array(g[key]) * w
            lean[k] += g["lean"] * w * ex
            side[k] += g["side"] * w * ex
            drop[k] += g["drop"] * w * d.H
            twist[k] += g["twist"] * w
            hp[k] += g["pitch"] * w
            hy[k] += g["yaw"] * w
            hr[k] += g["roll"] * w
    slow = .75 + .35 * st.weight                                 # hips lead, ribs follow, the head comes last; heavy bodies take longer
    twist, side = late(twist, .035 * slow, fps), late(side, .035 * slow, fps)
    lean = late(lean, .045 * slow, fps)
    hp, hy, hr = (late(v, .085 * slow, fps) for v in (hp, hy, hr))
    listen(c, body, timed, n, fps, ex, calm, {"lean": lean, "side": side, "drop": drop, "hp": hp, "hy": hy, "hr": hr, "wag": wag}, d.H, temper(ch)[0])
    # wild arms while tripping
    ly = body.lying
    heads0 = np.c_[body.root, np.full(n, d.H * .78)]
    gyaw, gpitch = _gaze(c, body, timed, n, fps, speaking, prop, head_pos, heads0)
    want = np.zeros(n)
    for k in range(n):
        want[k] = same_side(float(wrap(cheat(gyaw[k], .30, .92 if not body.moving[k] else 1.25) - body.yaw[k])), want[k - 1] if k else 0.0, 1.15)
    wantp = np.clip(gpitch * .6, -.45, .42)
    lag = smooth(np.c_[want, wantp], fps * .10)
    wag = np.maximum(wag, body.flap * .2)
    hand = smooth(hand.reshape(n, 6), fps * .035).reshape(n, 2, 3)
    sq = _squash(body, n, fps, st.bounce)
    act = {"lean": lean, "side": side, "drop": drop, "pitch": lag[:, 1] + hp, "yaw": lag[:, 0] + hy, "roll": hr + side * .3, "squash": sq, "rear": rear,
           "bow": np.zeros(n), "paw_w": paw, "wag": wag, "mood": mood, "reachup": np.zeros(n)}
    if d.family == "biped":
        joints, head, err, extra = _biped(ch, body, act, reach, hand, twist, head_pos, rooms, c, n, fps)
    else:
        joints, head, err, extra = (quadruped if d.family == "quad" else serpent).pose(ch, body, act, reach, hand, n, fps)
    if ch.appearance.clothing == "dress" and d.family == "biped":
        extra["cloth"] = cloth.skirt(ch, joints, body.yaw, sq, fps)
    if d.hands == "hands":
        extra["grip"], extra["hold"] = handshape.hands(reach, n, fps)
        extra["grip"] = handshape.support(extra["grip"], joints[:, [J["l_hand"], J["r_hand"]]], extra["hold"], d.limb * 3)
    else:
        press = np.zeros((n, 7))
        for r in reach:
            if r.get("haul") == "push":
                k = np.arange(max(0, r["k0"]), min(n, r["k1"]))
                w = ss((k - r["k0"]) / max(1, r["in"])) * ss((r["k1"] - k) / max(1, r["out"]))
                press[k] = np.c_[r["surface"][k], np.tile([*r["dir"], 0.0], (len(k), 1)), w]
        if press.any():
            extra["press"] = press
    face = face_tracks(n, fps, emo, cues, energy, zlib.crc32(c.encode()), holds)
    strain(face, c, timed, n, fps, speaking)
    for t0, t1 in soft:                                      # in somebody's arms the eyes nearly close and the cheeks rise, after the touch and not before it
        w = ss((np.arange(n) / fps - t0) / .35) * ss((t1 - np.arange(n) / fps) / .30)
        for key, to in (("lid", .30), ("cheek", .7), ("brow_h", .12)):
            face[:, FI[key]] += (np.minimum(face[:, FI["lid"]], to) - face[:, FI["lid"]] if key == "lid" else to - face[:, FI[key]]) * w * .9
    # eyes lead the head: gaze = where it should look minus where the head points now
    face[:, FI["gaze_x"]] = np.clip((want - lag[:, 0]) * 1.1 + want * .12, -.55, .55)
    face[:, FI["gaze_y"]] = np.clip((wantp - lag[:, 1]) * 1.2 + wantp * .5, -.45, .45)
    drag = _spring(joints[:, J["head"]], fps) * (.6 + .4 * st.bounce)
    lim = d.H * .30
    ln = np.linalg.norm(drag, axis=1, keepdims=True)
    drag = drag * np.minimum(1, lim / np.maximum(ln, 1e-6))
    def lagging(freq, zeta, most):
        v = _spring(joints[:, J["head"]], fps, freq, zeta) * (.6 + .4 * st.bounce)
        return v * np.minimum(1, most * lim / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-6))
    if ch.appearance.ears not in ("none", "human", "horns"):
        q = manner(ch)["ears_late"]
        extra["ears"] = lagging(2.4 * (1 - .38 * q), .32 - .08 * q, 1 + .3 * q)
    if ch.appearance.hair == "mane":
        extra["mane"] = lagging(1.5, .30, 1.15)
    still = body.planted & (body.lying[:, None] < .02) & (d.family != "snake")
    return Actor(joints, head, body.yaw, face, sq, drag, body.foot_pitch, still, err, **{f"x_{k}": v for k, v in extra.items()})


def strain(face, c, timed, n, fps, speaking) -> None:
    """Hard work shows in the face: clenched teeth and narrow eyes with every heave, wide eyes when the load is suddenly gone. A face that speaks is left to its words."""
    t = np.arange(n) / fps
    for x in timed:
        if not x.haul or x.beat.character != c:
            continue
        h, s = x.haul, t - x.t0
        hard = np.clip(.60 + .60 * effort(h, s), .15, 1) * ss((s - h.t_grip) / .15) * ss((h.t_move + .35 - s) / .30) * min(1, .55 + h.load)
        freed = ss((s - h.t_move - .10) / .12) * ss((h.t_move + .75 - s) / .35) * min(1, .4 + h.load)
        quiet = (speaking != c).astype(float)
        mix = lambda key, to, w: face.__setitem__((slice(None), FI[key]), face[:, FI[key]] * (1 - w) + to * w)
        mix("lid", np.minimum(face[:, FI["lid"]], .05), ss((hard - .55) / .15))      # shut tight, never half shut for long
        mix("brow_h", -.40, hard)
        mix("brow_tilt", .70, hard * .9)
        mix("cheek", .9, hard)
        for key, to in (("smile", -.45), ("m_open", .20), ("m_width", 1.12), ("m_teeth", 1.0)):
            mix(key, to, hard * quiet)
        for key, to in (("lid", 1.18), ("brow_h", .75), ("brow_tilt", -.15)):
            mix(key, to, freed)


def _biped(ch, body, act, reach, hand, twist, head_pos, rooms, c, n, fps):
    """Two-legged rigs: people, upright animals, dinosaurs and birds differ in posture, neck, arms and leg joints."""
    d, sp, t, sq = body.d, body.d.spec, np.arange(n) / fps, act["squash"]
    lean, side, drop, ly = act["lean"], act["side"], act["drop"], body.lying
    joints, head, err = np.zeros((n, len(JOINTS), 3)), np.zeros((n, 3)), np.zeros(n)
    legs, neckline, tail0 = np.zeros((n, 2, 4, 3)), np.zeros((n, 5, 3)), np.zeros((n, 3))
    deep = .5 * d.leg                                                               # short legs cannot crouch as far as the gesture asks: ease into the limit
    drop = np.where(drop > deep, deep + .2 * d.leg * np.tanh((drop - deep) / (.2 * d.leg)), drop)
    back = min(d.torso * math.sin(d.lean) * .42, .30 * d.leg)                       # the hips sit behind the feet when the body leans, so it balances
    up = np.array([0, 0, 1.])
    hand0 = RESTS.get(ch.appearance.rig, REST)
    front = np.full(n, 9.0)
    for o, h in head_pos.items():
        if o != c and d.lean < .5:
            front = np.minimum(front, (np.linalg.norm(h[:, :2] - body.root, axis=1) - rooms[o] - d.limb * 2) / d.arm)
    front = smooth(np.clip(front, .08, 1.2)[:, None], fps * .12)[:, 0]
    for k in range(n):
        y = body.yaw[k]
        fwd, left = np.array([math.cos(y), math.sin(y), 0]), np.array([-math.sin(y), math.cos(y), 0])
        root = np.array([*body.root[k], 0.])
        feet = body.feet[k]
        # hips ride on the legs like an inverted pendulum
        spread = np.max(np.linalg.norm(feet[:, :2] - root[:2], axis=1))
        reach_z = math.sqrt(max((.45 * d.leg) ** 2, (d.leg * 1.04) ** 2 - max(0, spread - d.hipw) ** 2))
        clear = max(0, min(feet[0, 2], feet[1, 2]) - d.foot - body.air[k])
        hz = d.foot + reach_z - .04 * d.leg + body.air[k] + clear * .9 - drop[k]
        S, Lx = body.sitting[k], ly[k]
        hz = hz * (1 - S) + (d.girth * .80) * S
        hz = hz * (1 - Lx) + (d.girth * .92 + body.air[k]) * Lx
        hips = root + up * hz - fwd * back * (1 - Lx)
        a = (d.lean * (1 - .3 * S) + lean[k] * (1 - .6 * d.lean)) * (1 - Lx) + 1.42 * Lx - .10 * S
        spine = unit(up * math.cos(a) + fwd * math.sin(a) + left * side[k])
        L = d.torso * sq[k]
        chest, neck = hips + spine * L * .72, hips + spine * L
        # head
        turn = act["yaw"][k] * (1 - .5 * Lx)
        pitch = act["pitch"][k] - .35 * (a - d.lean * (1 - Lx)) * (1 - Lx) - .25 * Lx
        hdir = unit(spine * (.55 - .35 * d.lean) + up * .45 + fwd * .10 * math.sin(pitch))
        nd = unit(up * (1 - sp.neck_fwd) + fwd * sp.neck_fwd + spine * .25)
        centre = neck + nd * d.neck + hdir * d.head * .80
        neckline[k] = [neck + (centre - neck) * u - fwd * d.neck * .20 * math.sin(math.pi * u) * (sp.neck_fwd > 0) for u in np.linspace(0, .9, 5)]
        if d.hands == "mouth":
            goal, w, size = quadruped._mouth_goal(reach, k)
            if goal is not None:
                away = unit(goal - neck)
                q = goal - unit(away + fwd * .3) * (d.mouth + size * .6)
                bend = q - centre
                lim = d.torso * .85 + d.neck
                bend = bend * min(1, lim / max(1e-6, np.linalg.norm(bend))) * w
                chest, neck, centre = chest + bend * .55, neck + bend * .82, centre + bend
                neckline[k] += bend * np.linspace(.82, 1, 5)[:, None]
                dirn = unit(goal - centre + away * d.mouth * 2)
                pitch = pitch * (1 - w) - math.asin(np.clip(dirn[2], -1, 1)) * w
                turn += (same_side(float(wrap(math.atan2(dirn[1], dirn[0]) - y)), turn) - turn) * w * .8      # the snout points at what it touches; a little of the turn towards the audience stays
                err[k] = 0
        head[k] = (y + turn, pitch, act["roll"][k] + side[k] * .2)
        jt = joints[k]
        jt[J["hips"]], jt[J["chest"]], jt[J["neck"]], jt[J["head"]] = hips, chest, neck, centre
        ty = y + twist[k]
        tl = np.array([-math.sin(ty), math.cos(ty), 0])
        tf = np.array([math.cos(ty), math.sin(ty), 0])
        run = body.moving[k]
        for h, (s, nm) in enumerate(((1, "l"), (-1, "r"))):
            sho = hips + spine * L * .86 + tl * s * d.show
            tgt = hand[k, h].copy()
            if run and sp.arm < .3 and d.lean > .5:
                tgt = tgt + np.array([.06 * math.sin(t[k] * 9), 0, .08 * math.sin(t[k] * 9)])
            elif run and not sp.wings and not (act["paw_w"][k] or abs(tgt[2] - hand0[2]) > .35):
                opp = np.dot(feet[1 - h] - root, fwd) / d.leg       # arms swing against the legs
                m = 1.0 if run == 2 else .62
                tgt = np.array([np.clip(opp * m, -.7, .8) + (.18 if run == 2 else .05), .24, -.46 + .18 * abs(opp) if run == 2 else -.82])
            if Lx > .01:
                fl = np.array([.95, .45, .35 * math.sin(t[k] * 26 + h * 2) + .1])
                tgt = tgt * (1 - Lx) + fl * Lx
            tgt[0] = min(tgt[0], front[k])                     # no room in front: gesture close to the chest
            goal = sho + (tf * tgt[0] + tl * s * tgt[1] + up * tgt[2]) * d.arm
            hold = _hold(reach, k, h, tl, goal) if d.hands == "hands" else None
            if hold is not None:
                goal = hold
            elbow, end = ik(sho, goal, d.arm * .5, d.arm * .5, -tf * .7 + tl * s * .6 - up * .4)
            end[2] = max(end[2], d.limb)
            if hold is not None:
                err[k] = max(err[k], np.linalg.norm(end - hold))
            jt[J[nm + "_sho"]], jt[J[nm + "_elb"]], jt[J[nm + "_hand"]] = sho, elbow, end
            hip = hips + left * s * d.hipw - up * d.girth * .30 * (1 - S)
            foot = feet[h].copy()
            planned = foot
            if sp.hock:
                hip, knee, hock, foot = legs[k, h] = quadruped.dog_leg(hip, foot, d.leg, fwd, False)
            else:
                knee, foot = ik(hip, foot, d.leg * .5, d.leg * .5, fwd + left * s * .25, 1.6 if body.planted[k, h] else 1.35)
                legs[k, h] = hip, knee, knee + (foot - knee) * .7, foot
            body.peel(k, h, foot - planned)
            jt[J[nm + "_hip"]], jt[J[nm + "_knee"]], jt[J[nm + "_foot"]] = hip, knee, foot
        tail0[k] = hips - (fwd * math.cos(a) - up * math.sin(a) * .2) * d.girth * .75 - spine * d.girth * .10
    extra = {"legs": legs, "neckline": neckline, "tail": quadruped.tail(ch, body, tail0, act, n, fps)}
    if sp.wings:
        lift = np.clip((hand[:, :, 2] - rest_z(ch)) * .9, 0, 1)
        act["wing"] = np.maximum(lift, np.where(body.moving == 2, .45, 0)[:, None])
        extra["wings"] = quadruped.wings(d, body, joints, act, n, fps, reach)
    return joints, head, err, extra


def rest_z(ch):
    return RESTS.get(ch.appearance.rig, REST)[2]


def _hold(reach, k, h, tl, goal):
    """Blend a hand toward whatever it is holding, catching or reaching for."""
    for r in reach:
        if r["k0"] <= k < r["k1"] and r.get("only", h) == h and not (h == 0 and any(a <= k < z for a, z in r.get("free", ()))):
            w = min(1, (k - r["k0"]) / max(1, r["in"])) if r["in"] else 1.0
            w = min(w, (r["k1"] - k) / max(1, r["out"])) if r["out"] else w
            ahead = np.array([tl[1], -tl[0], 0])                 # at the sides and a little on the near half: the thing stays in view and has a free side for others
            p = r["pts"][k, h] if "pts" in r else r["pos"][k] + tl * (1 if h == 0 else -1) * r["size"] * .80 - ahead * r["size"] * .45
            w = float(ss(w))
            return goal * (1 - w) + p * w if w < 1 else p
    return None
