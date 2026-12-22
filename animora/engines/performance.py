"""Bakes a scene into per-frame skeletons, faces and props. Both renderers and the QA engine read this bake."""
from __future__ import annotations
import json, math, zlib
from dataclasses import dataclass, field
from pathlib import Path
import numpy as np
from ..schemas import Character, Scene
from . import props as P
from .face import FI, face_tracks, smooth
from .gestures import POSTURE, REST, env, gesture
from .locomotion import CAMERA_YAW, Body, cheat, ss, wrap
from .schedule import Timed, parse_xy, schedule
from .skeleton import J, JOINTS, Dims, ik, unit

GESTURES = {"wave", "point", "shrug", "laugh", "gasp", "cheer", "facepalm", "nod", "shake_head", "dance"}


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


@dataclass
class Bake:
    fps: float
    n: int
    actors: dict[str, Actor]
    props: dict[str, dict]        # pos (n,3), roll (n), axis (n), held
    events: list[dict]
    timed: list[Timed] = field(default_factory=list)

    def save(self, path: Path) -> None:
        arr = {f"a|{c}|{k}": v for c, a in self.actors.items() for k, v in vars(a).items()}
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


def _bodies(scene, chars, timed, n, fps):
    from .schedule import Marks
    marks = Marks(scene, chars)
    bodies: dict[str, Body] = {}
    centre = np.mean([marks.pos[c] for c in chars], axis=0)
    for c, ch in chars.items():
        p = np.array(marks.pos[c], float)
        others = [np.array(marks.pos[o]) for o in chars if o != c]
        to = (min(others, key=lambda q: np.linalg.norm(q - p)) if others else centre) - p
        yaw = cheat(math.atan2(to[1], to[0])) if others else CAMERA_YAW
        bodies[c] = Body(n, fps, Dims(ch), p, yaw, ch.motion)
    busy = {c: 0.0 for c in chars}

    def yaw_to(who, target, t):
        xy = parse_xy(target) or marks.pos.get(target)
        if target in bodies:
            xy = tuple(bodies[target].root[bodies[target].i(t)])
        if xy is None:
            return None
        d = np.array(xy) - bodies[who].root[bodies[who].i(t)]
        return math.atan2(d[1], d[0]) if np.hypot(*d) > .05 else None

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
        if v in ("walk", "run", "push", "pull"):
            to = marks.resolve(who, b.target)
            src = np.array(marks.pos[who], float)
            end = None
            if b.target in marks.pos:
                q = np.array(marks.pos[b.target]) - np.array(to)
                end = cheat(math.atan2(q[1], q[0]), .30)
            if v in ("push", "pull"):
                q = np.array(to) - src
                heading = math.atan2(q[1], q[0]) + (math.pi if v == "pull" else 0)
                body.travel(x.t0, x.t1, to, "walk", heading)
                k0, k1 = body.i(x.t0), body.i(x.t1)
                body.lean[k0:k1] += (.30 if v == "push" else -.22) * np.sin(np.pi * np.linspace(0, 1, k1 - k0)) ** .4
                if v == "pull":
                    body.yaw[k0:] = body.yaw[k0] + np.array([wrap(heading - body.yaw[k0]) * ss(k / (.24 * fps)) for k in range(n - k0)])
                if b.target in marks.pos:
                    marks.pos[b.target] = to
            else:
                mid = body.i((x.t0 + x.t1) / 2)
                blocks = [(o.root[mid], (o.d.girth + max(body.d.girth, body.d.head)) * 1.2) for c, o in bodies.items() if c != who]
                body.travel(x.t0, x.t1, to, v, end, blocks)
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
        elif v in ("turn", "look", "point", "grab", "throw", "give") and b.target:
            y = yaw_to(who, b.target, x.t0)
            if y is not None and v != "look":
                body.turn(x.t0, cheat(y, .30))
        elif v == "cheer":
            for q in range(2):
                body.squash.append((x.t0 + .25 + q * .55, -.10))
        if v == "toss_up" and b.outcome in ("bonk", "slip") and parse_xy(b.target):
            held = next((p.id for p in scene.props if p.held_by == who), scene.props[0].id if scene.props else None)
            if held:
                marks.pos[held] = parse_xy(b.target)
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


def bake(scene: Scene, chars: dict[str, Character], lines: dict[str, dict], fps: float) -> Bake:
    """lines: beat id -> {dur, cues [(t0,t1,viseme)], env (100 Hz loudness 0..1)}"""
    from .props_track import prop_tracks          # split out to keep files small
    timed, total = schedule(scene, chars, {k: v["dur"] for k, v in lines.items()})
    n = int(math.ceil(total * fps))
    bodies = _bodies(scene, chars, timed, n, fps)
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
    prop, reach, prop_events, impulses = prop_tracks(scene, chars, bodies, timed, n, fps)
    for c, t, k in impulses:
        bodies[c].squash.append((t, k))
    actors, events = {}, list(prop_events)
    head_pos = {c: np.c_[b.root, np.full(n, b.d.H * .78)] for c, b in bodies.items()}
    rooms = {c: max(b.d.head * 1.15, b.d.girth) for c, b in bodies.items()}
    for c, ch in chars.items():
        actors[c] = _actor(c, ch, bodies[c], timed, n, fps, energy[c], speaking, cues[c], emo[c], prop, reach.get(c, []), head_pos, rooms)
        events += [{**e, "who": c} for e in bodies[c].events]
    for _ in range(3):
        clear_hands(actors, chars, fps)
    events.sort(key=lambda e: e["t"])
    return Bake(fps, n, actors, {k: {"pos": v["pos"], "roll": v["roll"], "axis": v["axis"], "held": v["held"]} for k, v in prop.items()}, events, timed)


def clear_hands(actors: dict[str, Actor], chars, fps: float) -> None:
    """Keeps gesturing hands out of other characters' heads and bodies."""
    for c, a in actors.items():
        d = Dims(chars[c])
        for o, b in actors.items():
            if o == c:
                continue
            q = Dims(chars[o])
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
        if x.beat.character == c and x.beat.kind == "action" and x.beat.target and x.beat.verb in ("look", "point", "grab", "run", "walk", "turn"):
            for k in range(int(x.t0 * fps), min(n, int(x.t1 * fps))):
                look[k] = x.beat.target
    flying = [p for p in prop.values()]
    for k in range(n):
        got = None
        for p in flying:
            if p["free"][k]:
                got = p["pos"][k]
        if got is None and look.get(k):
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


def _actor(c, ch, body, timed, n, fps, energy, speaking, cues, emo, prop, reach, head_pos, rooms) -> Actor:
    d, st = body.d, ch.motion
    t = np.arange(n) / fps
    phase = (zlib.crc32(c.encode()) % 628) / 100
    ex = st.exaggeration
    hand = np.tile(np.array([REST, REST]), (n, 1, 1))
    lean, side, drop, twist = body.lean.copy(), body.side.copy(), body.drop.copy(), body.twist.copy()
    hp, hy, hr = np.zeros(n), np.zeros(n), np.zeros(n)
    att = np.zeros((n, 3))
    for a, z, e in emo:
        att[int(max(0, a) * fps):int(z * fps) + 1] = POSTURE[e]
    att = smooth(att, fps * .09) * ex
    lean, hp, drop = lean + att[:, 0], hp + att[:, 1], drop + att[:, 2] * d.H
    # breathing and weight shift, only when standing
    calm = 1 - np.clip(smooth((body.moving > 0).astype(float)[:, None], fps * .08)[:, 0], 0, 1)
    breath = np.sin(t * 2 * np.pi * .32 + phase)
    lean += .012 * breath * calm
    side += .030 * np.sin(t * 2 * np.pi * .17 + phase) * calm
    drop += (.004 + .004 * breath) * d.H * calm
    holds = []
    for q, x in enumerate(timed):
        b = x.beat
        if b.character != c:
            continue
        k0, k1 = body.i(x.t0), body.i(x.t1)
        verb = b.verb if b.kind == "action" else "talk" if b.kind == "line" else None
        if verb not in GESTURES and verb != "talk":
            continue
        if verb == "laugh":
            holds += [(x.t0 + .12 + i * .16, x.t0 + .12 + i * .16 + .1, "D") for i in range(int((x.t1 - x.t0 - .3) / .16))]
        if verb == "gasp":
            holds.append((x.t0 + .08, x.t1 - .15, "E"))
        for k in range(k0, k1):
            if verb == "talk" and body.moving[k] == 2:
                continue
            u = (k - k0) / max(1, k1 - k0)
            g = gesture(verb, u, t[k] - x.t0, ex, q % 2, energy[k], b.emotion)
            w = g["w"]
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
    # wild arms while tripping
    ly = body.lying
    heads0 = np.c_[body.root, np.full(n, d.H * .78)]
    gyaw, gpitch = _gaze(c, body, timed, n, fps, speaking, prop, head_pos, heads0)
    want = np.array([np.clip(wrap(cheat(gyaw[k], .30, .92 if not body.moving[k] else 1.25) - body.yaw[k]), -1.15, 1.15) for k in range(n)])
    wantp = np.clip(gpitch * .6, -.45, .42)
    lag = smooth(np.c_[want, wantp], fps * .10)
    joints = np.zeros((n, len(JOINTS), 3))
    head = np.zeros((n, 3))
    err = np.zeros(n)
    hand = smooth(hand.reshape(n, 6), fps * .035).reshape(n, 2, 3)
    sq = _squash(body, n, fps, st.bounce)
    up = np.array([0, 0, 1.])
    front = np.full(n, 9.0)
    for o, h in head_pos.items():
        if o != c:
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
        hips = root + up * hz
        a = lean[k] * (1 - Lx) + 1.42 * Lx - .10 * S
        spine = unit(up * math.cos(a) + fwd * math.sin(a) + left * side[k])
        L = d.torso * sq[k]
        chest, neck = hips + spine * L * .72, hips + spine * L
        # head
        turn = lag[k, 0] * (1 - .5 * Lx) + hy[k]
        pitch = lag[k, 1] + hp[k] - .35 * a * (1 - Lx) - .25 * Lx
        hdir = unit(spine * .55 + up * .45 + fwd * .10 * math.sin(pitch))
        centre = neck + hdir * d.head * .80
        head[k] = (y + turn, pitch, hr[k] + side[k] * .5)
        jt = joints[k]
        jt[J["hips"]], jt[J["chest"]], jt[J["neck"]], jt[J["head"]] = hips, chest, neck, centre
        ty = y + twist[k]
        tl = np.array([-math.sin(ty), math.cos(ty), 0])
        tf = np.array([math.cos(ty), math.sin(ty), 0])
        run = body.moving[k]
        for h, (s, nm) in enumerate(((1, "l"), (-1, "r"))):
            sho = hips + spine * L * .86 + tl * s * d.show
            tgt = hand[k, h].copy()
            if run and not reach:
                opp = np.dot(feet[1 - h] - root, fwd) / d.leg       # arms swing against the legs
                m = 1.0 if run == 2 else .62
                tgt = np.array([np.clip(opp * m, -.7, .8) + (.18 if run == 2 else .05), .24, -.46 + .18 * abs(opp) if run == 2 else -.82])
            if Lx > .01:
                fl = np.array([.95, .45, .35 * math.sin(t[k] * 26 + h * 2) + .1])
                tgt = tgt * (1 - Lx) + fl * Lx
            tgt[0] = min(tgt[0], front[k])                     # no room in front: gesture close to the chest
            goal = sho + (tf * tgt[0] + tl * s * tgt[1] + up * tgt[2]) * d.arm
            hold = _hold(reach, k, h, tl, goal)
            if hold is not None:
                goal = hold
            elbow, end = ik(sho, goal, d.arm * .5, d.arm * .5, -tf * .7 + tl * s * .6 - up * .4)
            end[2] = max(end[2], d.limb)
            if hold is not None:
                err[k] = max(err[k], np.linalg.norm(end - hold))
            jt[J[nm + "_sho"]], jt[J[nm + "_elb"]], jt[J[nm + "_hand"]] = sho, elbow, end
            hip = hips + left * s * d.hipw - up * d.girth * .30 * (1 - S)
            foot = feet[h].copy()
            knee, foot = ik(hip, foot, d.leg * .5, d.leg * .5, fwd + left * s * .25, 1.6 if body.planted[k, h] else 1.35)
            jt[J[nm + "_hip"]], jt[J[nm + "_knee"]], jt[J[nm + "_foot"]] = hip, knee, foot
    face = face_tracks(n, fps, emo, cues, energy, zlib.crc32(c.encode()), holds)
    # eyes lead the head: gaze = where it should look minus where the head points now
    face[:, FI["gaze_x"]] = np.clip((want - lag[:, 0]) * 1.1 + (gyaw * 0 + want) * .12, -.55, .55)
    face[:, FI["gaze_y"]] = np.clip((wantp - lag[:, 1]) * 1.2 + wantp * .5, -.45, .45)
    drag = _spring(joints[:, J["head"]], fps) * (.6 + .4 * st.bounce)
    lim = d.H * .30
    ln = np.linalg.norm(drag, axis=1, keepdims=True)
    drag = drag * np.minimum(1, lim / np.maximum(ln, 1e-6))
    return Actor(joints, head, body.yaw, face, sq, drag, body.foot_pitch, body.planted & (body.lying[:, None] < .02), err)


def _hold(reach, k, h, tl, goal):
    """Blend a hand toward whatever it is holding, catching or reaching for."""
    for r in reach:
        if r["k0"] <= k < r["k1"]:
            w = min(1, (k - r["k0"]) / max(1, r["in"])) if r["in"] else 1.0
            w = min(w, (r["k1"] - k) / max(1, r["out"])) if r["out"] else w
            p = r["pos"][k] + tl * (1 if h == 0 else -1) * r["size"] * .92
            w = float(ss(w))
            return goal * (1 - w) + p * w if w < 1 else p
    return None
