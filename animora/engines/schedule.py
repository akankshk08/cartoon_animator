"""Turns beats into absolute times, using the real length of every recorded line."""
from __future__ import annotations
import math
from dataclasses import dataclass, replace
from ..schemas import Beat, Character, Scene
from . import pursuit
from .physics import Haul, flight, haul, share
from .skeleton import Dims

HEAD, TAIL = 0.4, 0.8            # quiet time before the first beat / after the last
WALK, RUN = 0.95, 2.6            # metres per second for a character 1 m tall
DUR = {"jump": 1.1, "sit": .9, "stand": .8, "fall": 1.5, "turn": .5, "climb": 1.8, "grab": .8, "hold": .3, "throw": 1.3,
       "toss_up": 2.3, "drop": 1.4, "dance": 3.0, "wave": 1.3, "point": 1.1, "shrug": 1.0, "laugh": 1.7, "gasp": 1.0,
       "nod": .8, "shake_head": .9, "look": .7, "give": 1.7, "cheer": 1.5, "facepalm": 1.3, "push": 2.2, "pull": 2.4,
       "eat": 2.2, "roar": 1.9, "fly": 2.2, "punch": .95, "dodge": .9, "hug": 2.5, "high_five": 1.1, "sniff": 1.4, "cry": 2.2, "stumble": 1.2}
HANDOVER = (.32, .46, .60)        # shares of a handover: held out, both have it, let go
LED = "_lead"                   # marks a movement that follows from somebody else's action
TRAVEL = ("walk", "run", "chase", "sneak")


@dataclass
class Timed:
    beat: Beat
    t0: float
    t1: float
    haul: Haul | None = None
    prop: str | None = None                    # the object this action moves
    land: tuple[float, float] | None = None    # where a loose object comes to rest
    way: tuple | None = None                   # a path with turns, when it is not a straight line
    led: bool = False                          # follows from somebody else's action; the script has no beat for it


def parse_xy(target: str | None) -> tuple[float, float] | None:
    try:
        x, y = (float(v) for v in (target or "").split(","))
        return (x, y) if math.isfinite(x) and math.isfinite(y) else None
    except ValueError:
        return None


class Marks:
    """Tracks where everybody is, so that distances (and so durations) are right."""

    def __init__(self, scene: Scene, chars: dict[str, Character], physics: str = "cartoon"):
        self.pos: dict[str, tuple[float, float]] = {}
        self.physics, self.props = physics, {p.id: p for p in scene.props}
        self.dims = {c: Dims(ch) for c, ch in chars.items()}
        self.hauls: dict[str, Haul] = {}
        self.crews: dict[str, list] = {}           # beat of the first one at a load -> everybody who works on it at the same time
        self.chases: dict[str, pursuit.Pursuit] = {}
        self.scene, self.way = scene, {}
        self.holder = {p.id: p.held_by if p.held_by in chars else None for p in scene.props}
        n = len(chars)
        for i, cid in enumerate(chars):
            self.pos[cid] = tuple(scene.marks.get(cid, ((i - (n - 1) / 2) * 1.5, 0.0)))
        for p in scene.props:
            self.pos[p.id] = tuple(p.at) if p.at else self.pos.get(p.held_by or "", (0.0, -.2))
        self.chars = chars

    def resolve(self, who: str, target: str | None, gap: float = .62) -> tuple[float, float]:
        xy = parse_xy(target)
        if xy:
            return self.clear(who, xy)
        if target not in self.pos:
            return self.pos[who]
        tx, ty = self.pos[target]
        x, y = self.pos[who]
        d = math.hypot(tx - x, ty - y)
        if target in self.chars:                      # talking distance grows with body size
            stop = .72 + self._room(who) + self._room(target)
        else:
            stop = self.reach(who, target)
        if d <= stop:
            return (x, y)
        return (tx - (tx - x) / d * stop, ty - (ty - y) / d * stop)

    def clear(self, who: str, at: tuple[float, float], but: str = "") -> tuple[float, float]:
        """The nearest free place: nobody stops inside somebody else."""
        x, y = at
        for _ in range(3):
            moved = False
            for c in self.chars:
                if c in (who, but):
                    continue
                ox, oy = self.pos[c]
                wide = self._room(who) + self._room(c) + .12
                deep = (self.dims[who].girth + self.dims[c].girth) * 1.15 + .55      # room on the screen as well as on the ground
                if abs(x - ox) < wide and abs(y - oy) < deep:
                    side = (x - ox) or (ox - self.pos[who][0]) or 1.0
                    x, moved = ox + math.copysign(wide, side), True
            if not moved:
                break
        return (x, y)

    def carried(self, who: str) -> str | None:
        return next((p for p, h in self.holder.items() if h == who), None)

    def handle(self, b: Beat) -> tuple[str | None, tuple[float, float] | None]:
        """Follows objects from hand to hand and to where they land. Returns the object and its landing place."""
        who = b.character
        for p, h in self.holder.items():
            if h:
                self.pos[p] = self.pos[h]
        if b.verb in ("push", "pull"):
            return self.prop_for(who, b), None
        if b.verb == "grab":
            pid = b.target if b.target in self.props else next((p for p in self.props if not self.holder[p]), None)
            if pid:
                self.holder[pid] = who
            return pid, None
        if b.verb == "eat":
            return (b.target if b.target in self.props else self.carried(who)), None
        pid = self.carried(who)
        if pid is None or b.verb not in ("toss_up", "throw", "give", "drop"):
            return None, None
        if b.verb == "toss_up" and b.outcome in ("", "catch"):
            return pid, None
        goal = b.to or b.target
        if b.verb in ("throw", "give") and goal in self.chars and goal != who and b.outcome in ("", "catch"):
            self.holder[pid] = goal
            return pid, None
        x, y = self.pos[who]
        side = 1.0 if not self.chars or x <= sum(self.pos[c][0] for c in self.chars) / len(self.chars) else -1.0
        d = self.dims[who]
        far = {"toss_up": 2.0, "throw": 2.4, "give": .8, "drop": .45 * d.H + d.half}[b.verb]
        if goal in self.chars and goal != who:                   # thrown at somebody, not caught: it bounces off
            tx, ty = self.pos[goal]
            s = math.copysign(1.0, tx - x or 1.0)
            land = (tx - s * (.55 + self._room(goal) * .6), ty - .45)
        else:
            land = parse_xy(goal) or (x + side * far, y - .1)
        self.holder[pid] = None
        self.pos[pid] = land
        return pid, land

    def _room(self, c: str) -> float:
        d = self.dims[c]
        return d.half + d.neck * d.spec.neck_fwd * .6 + d.mouth * .5 if d.family == "quad" else d.girth + (d.H * .18 if d.family == "snake" else d.torso * .5 * math.sin(d.lean))

    def reach(self, who: str, prop: str) -> float:
        """Distance from the root at which this body can take an object from the ground."""
        d, r = self.dims[who], self.props[prop].size if prop in self.props else .13
        if d.family == "quad":
            return d.half + d.neck * .5 + d.mouth * .75 + r * .5
        if d.family == "snake":
            return d.H * .42 + r
        if d.hands == "mouth" or d.lean > .5:
            return d.torso * .8 + d.head * .6 + r
        return max(.34, .22 + .12 * d.H + max(0, r - .15))

    def prop_for(self, who: str, b: Beat) -> str | None:
        """The object of a push or pull. Films made before version 2 named only a place; those mean the nearest object."""
        if b.target in self.props:
            return b.target
        x = self.pos[who]
        free = [p for p in self.props if not self.props[p].held_by]
        return min(free or self.props, key=lambda p: math.dist(self.pos[p], x), default=None)

    def team(self, b: Beat, pid: str) -> tuple[str, float] | None:
        """(first beat, seconds after it) when this push or pull starts together with another one on the same load."""
        beats = self.scene.beats
        k, late = next((i for i, x in enumerate(beats) if x is b or x.id == b.id), 0), 0.0
        while k > 0 and beats[k].with_previous:
            late += beats[k].offset
            k -= 1
            a = beats[k]
            crew = self.crews.get(a.id)
            if crew and a.verb == b.verb and crew[0][6] == pid and a.character != b.character and b.to in (None, a.to):
                return a.id, max(0.0, late)
        return None

    def settle(self, who: str, pid: str, h: Haul) -> None:
        off = h.c.off if h.pull else -h.c.off
        self.pos[pid] = h.dest
        self.pos[who] = (h.push_to[0] + h.dir[0] * off - h.dir[1] * h.aside, h.push_to[1] + h.dir[1] * off + h.dir[0] * h.aside)

    def plan_haul(self, who: str, b: Beat) -> Haul | None:
        pid = self.prop_for(who, b)
        if pid is None:
            return None
        speed = gait_speed(self.chars[who], "walk")
        mate = self.team(b, pid)
        if mate:
            crew = self.crews[mate[0]]
            first = crew[0][0]
            own = haul(self.dims[who], self.chars[who], self.props[pid], self.pos[who], first.start, first.dest, b.verb, speed, self.physics, b.duration)
            crew.append((own, self.dims[who], self.chars[who], mate[1], speed, self.pos[who], pid, b.id))
            for h, q in zip(share([c[:6] for c in crew], self.props[pid], self.physics), crew):
                self.hauls[q[7]] = h
                self.settle(q[2].id, pid, h)
            return self.hauls[b.id]
        obj, me = self.pos[pid], self.pos[who]
        to = parse_xy(b.to) or (self.pos[b.to] if b.to in self.pos else None) or parse_xy(b.target)
        if to is None:
            s = 1.0 if obj[0] >= me[0] else -1.0
            to = (obj[0] + s * (1.8 if b.verb == "push" else -1.6), obj[1])
        h = haul(self.dims[who], self.chars[who], self.props[pid], me, obj, to, b.verb, speed, self.physics, b.duration)
        if h.pull and self.dims[who].family == "snake" and h.t_walk:   # it first lays its body out along the line of the pull
            extra = .8 * self.dims[who].length / gait_speed(self.chars[who], "walk")
            h = replace(h, t_walk=h.t_walk + extra, t_grip=h.t_grip + extra, t_move=h.t_move + extra, t_end=h.t_end + extra, total=h.total + extra)
        self.crews[b.id] = [(h, self.dims[who], self.chars[who], 0.0, speed, me, pid, b.id)]
        self.settle(who, pid, h)
        return h


def gait_speed(c: Character, verb: str) -> float:
    base = RUN if verb in ("run", "chase") else WALK * .55 if verb == "sneak" else WALK
    base *= {"quadruped": 1.25, "dragon": 1.2, "snake": .85, "bird": .9, "dinosaur": 1.05}.get(c.appearance.rig, 1.0)
    return base * (.55 + .45 * c.appearance.height) / (.75 + .25 * c.motion.weight)


def beat_duration(b: Beat, marks: Marks, chars: dict[str, Character], audio: dict[str, float]) -> float:
    if b.kind == "line":
        c = chars.get(b.character)
        return audio.get(b.id, .35 + len(b.text) / 14) + (c.voice.pause if c else .2)
    if b.kind == "pause":
        return b.duration or .6
    c = chars[b.character]
    if b.verb in ("push", "pull"):
        h = marks.plan_haul(b.character, b)
        if h is None:
            return b.duration or DUR[b.verb]
        marks.hauls[b.id] = h
        return h.total
    if b.verb == "chase" and (q := pursuit.plan(marks, b, gait_speed)):
        marks.chases[b.id] = q
        marks.pos[b.character], marks.way[b.character] = q.trail[-1], q.trail
        if q.lead:
            marks.pos[q.leader], marks.way[q.leader] = q.lead[-1], q.lead
        return q.total
    if b.verb in TRAVEL:
        to = marks.resolve(b.character, b.target)
        marks.way[b.character] = (marks.pos[b.character], to)
        d = math.dist(marks.pos[b.character], to)
        travel = d / gait_speed(c, b.verb) + .25
        marks.pos[b.character] = to
        return b.duration or max(.5, travel)
    if b.verb == "throw" and b.target in chars and not b.duration:
        return .85 + flight(math.dist(marks.pos[b.character], marks.pos[b.target]))
    if b.verb in ("hug", "high_five", "punch", "give") and partner(b, chars):
        gap = math.dist(marks.pos[b.character], marks.pos[partner(b, chars)])
        near = touch(marks, b)
        if gap > near + .05:
            marks.pos[b.character] = step_to(marks, b, near)
            return (b.duration or DUR[b.verb]) + (gap - near) / (gait_speed(c, "walk") * 1.3)
    if b.verb in ("jump", "fall", "fly", "dodge") and parse_xy(b.target):
        marks.pos[b.character] = parse_xy(b.target)
    elif b.verb == "fly" and b.target in marks.pos:
        marks.pos[b.character] = marks.resolve(b.character, b.target)
    elif b.verb == "stumble":
        x, y = marks.pos[b.character]
        s = 1 if parse_xy(b.target) is None or parse_xy(b.target)[0] >= x else -1
        marks.pos[b.character] = (x + s * .30 * c.appearance.height, y)
    return b.duration or DUR.get(b.verb, 1.0)


def partner(b: Beat, chars) -> str | None:
    """The other person of an action for two. "Gives X the lamp" and "gives the lamp to X" name them in different places."""
    return next((c for c in (b.to if b.verb == "give" else None, b.target) if c in chars and c != b.character), None)


def touch(marks: Marks, b: Beat) -> float:
    """How close two characters stand to touch."""
    a, o = marks.dims[b.character], marks.dims[partner(b, marks.chars)]
    room = marks._room(b.character) + marks._room(partner(b, marks.chars))
    return room + {"hug": .12, "high_five": .32, "punch": .30, "give": .30}[b.verb] * (a.H + o.H) / 2


def step_to(marks: Marks, b: Beat, gap: float) -> tuple[float, float]:
    (x, y), (tx, ty) = marks.pos[b.character], marks.pos[partner(b, marks.chars)]
    d = max(1e-6, math.hypot(tx - x, ty - y))
    return (tx - (tx - x) / d * gap, ty - (ty - y) / d * gap)


def schedule(scene: Scene, chars: dict[str, Character], audio: dict[str, float], physics: str = "cartoon") -> tuple[list[Timed], float]:
    marks, out, t = Marks(scene, chars, physics), [], HEAD
    prev_start, busy = HEAD, HEAD
    for b in scene.beats:
        if b.character and b.character not in chars:
            continue
        d = beat_duration(b, marks, chars, audio)
        pid, land = marks.handle(b) if b.kind == "action" else (None, None)
        start = max(0.0, (prev_start if b.with_previous else busy) + b.offset)
        q = marks.chases.get(b.id)
        if q and q.lead:                                       # the one who is chased runs too, though the script has no line for it
            flee = Beat(id=f"{b.id}{LED}", kind="action", character=q.leader, verb="run", target=f"{q.lead[-1][0]:.3f},{q.lead[-1][1]:.3f}", with_previous=True, reason=f"runs from {chars[b.character].name}")
            out.append(Timed(flee, start, start + q.run, way=q.lead, led=True))
        out.append(Timed(b, start + (pursuit.DELAY if q else 0), start + d, marks.hauls.get(b.id), pid, land, q and q.trail))
        if b.id in marks.hauls and marks.hauls[b.id].helps:   # another pair of hands changes the timing of everybody at the load
            for x in out:
                if x.haul and x.beat.id in marks.hauls:
                    x.haul = marks.hauls[x.beat.id]
                    x.t1 = x.t0 + x.haul.total
                    t, busy = max(t, x.t1), max(busy, x.t1)
        busy, prev_start = max(busy, start + d), start
        t = max(t, start + d)
    return out, t + TAIL
