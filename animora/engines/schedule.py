"""Turns beats into absolute times, using the real length of every recorded line."""
from __future__ import annotations
import math
from dataclasses import dataclass
from ..schemas import Beat, Character, Scene

HEAD, TAIL = 0.4, 0.8            # quiet time before the first beat / after the last
WALK, RUN = 0.95, 2.6            # metres per second for a character 1 m tall
DUR = {"jump": 1.1, "sit": .9, "stand": .8, "fall": 1.5, "turn": .5, "climb": 1.8, "grab": .8, "hold": .3, "throw": 1.3,
       "toss_up": 2.3, "drop": 1.4, "dance": 3.0, "wave": 1.3, "point": 1.1, "shrug": 1.0, "laugh": 1.7, "gasp": 1.0,
       "nod": .8, "shake_head": .9, "look": .7, "give": 1.0, "cheer": 1.5, "facepalm": 1.3, "push": 2.2, "pull": 2.4}


@dataclass
class Timed:
    beat: Beat
    t0: float
    t1: float


def parse_xy(target: str | None) -> tuple[float, float] | None:
    try:
        x, y = (float(v) for v in (target or "").split(","))
        return (x, y) if math.isfinite(x) and math.isfinite(y) else None
    except ValueError:
        return None


class Marks:
    """Tracks where everybody is, so that distances (and so durations) are right."""

    def __init__(self, scene: Scene, chars: dict[str, Character]):
        self.pos: dict[str, tuple[float, float]] = {}
        n = len(chars)
        for i, cid in enumerate(chars):
            self.pos[cid] = tuple(scene.marks.get(cid, ((i - (n - 1) / 2) * 1.5, 0.0)))
        for p in scene.props:
            self.pos[p.id] = tuple(p.at) if p.at else self.pos.get(p.held_by or "", (0.0, -.2))
        self.chars = chars

    def resolve(self, who: str, target: str | None, gap: float = .62) -> tuple[float, float]:
        xy = parse_xy(target)
        if xy:
            return xy
        if target not in self.pos:
            return self.pos[who]
        tx, ty = self.pos[target]
        x, y = self.pos[who]
        d = math.hypot(tx - x, ty - y)
        if target in self.chars:                      # talking distance grows with body size
            a, b = self.chars[who].appearance, self.chars[target].appearance
            stop = .72 + a.girth * a.height + b.girth * b.height
        else:
            stop = gap * .55
        if d <= stop:
            return (x, y)
        return (tx - (tx - x) / d * stop, ty - (ty - y) / d * stop)


def gait_speed(c: Character, verb: str) -> float:
    base = RUN if verb == "run" else WALK
    return base * (.55 + .45 * c.appearance.height) / (.75 + .25 * c.motion.weight)


def beat_duration(b: Beat, marks: Marks, chars: dict[str, Character], audio: dict[str, float]) -> float:
    if b.kind == "line":
        c = chars.get(b.character)
        return audio.get(b.id, .35 + len(b.text) / 14) + (c.voice.pause if c else .2)
    if b.kind == "pause":
        return b.duration or .6
    c = chars[b.character]
    if b.verb in ("walk", "run", "push", "pull"):
        to = marks.resolve(b.character, b.target)
        d = math.dist(marks.pos[b.character], to)
        travel = d / gait_speed(c, "run" if b.verb == "run" else "walk") + .25
        if b.verb in ("push", "pull"):
            travel *= 1.6
        marks.pos[b.character] = to
        return b.duration or max(.5, travel)
    if b.verb in ("jump", "fall") and parse_xy(b.target):
        marks.pos[b.character] = parse_xy(b.target)
    return b.duration or DUR.get(b.verb, 1.0)


def schedule(scene: Scene, chars: dict[str, Character], audio: dict[str, float]) -> tuple[list[Timed], float]:
    marks, out, t = Marks(scene, chars), [], HEAD
    prev_start, busy = HEAD, HEAD
    for b in scene.beats:
        if b.character and b.character not in chars:
            continue
        d = beat_duration(b, marks, chars, audio)
        start = max(0.0, (prev_start if b.with_previous else busy) + b.offset)
        out.append(Timed(b, start, start + d))
        busy, prev_start = max(busy, start + d), start
        t = max(t, start + d)
        # props that get knocked away move their mark so later runs chase the right place
        if b.verb == "toss_up" and b.outcome in ("bonk", "slip") and scene.props:
            held = next((p.id for p in scene.props if p.held_by == b.character), scene.props[0].id)
            to = parse_xy(b.target)
            if to:
                marks.pos[held] = to
        if b.verb in ("push", "pull", "throw") and b.target in marks.pos and b.verb != "throw":
            marks.pos[b.target] = marks.pos[b.character]
    return out, t + TAIL
