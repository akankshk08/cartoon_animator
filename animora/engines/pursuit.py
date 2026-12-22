"""A chase needs two runners. When the script only says who chases whom, the one who is chased is given a path as well, and both
run on one timeline: the pursuer follows the other's trail, round every turn and obstacle. Paths and stops the script does
give are kept, and somebody who is told to wait stays put."""
from __future__ import annotations
import math
from dataclasses import dataclass
import numpy as np

STAGE = 6.0                    # metres to either side of the middle that a set has room for
DELAY = .24                    # seconds before the pursuer sets off
MOVES = {"walk", "run", "chase", "sneak"}
WAITS = {"hold", "sit"}


@dataclass(frozen=True)
class Pursuit:
    leader: str
    lead: tuple | None         # the path given to the one who is chased; None when the script already moves them
    trail: tuple               # the pursuer's path
    run: float                 # seconds the leader is on the move
    total: float


def together(beats, b) -> list:
    """Everything that happens at the same time as this beat."""
    i = next((k for k, x in enumerate(beats) if x.id == b.id), None)
    if i is None:
        return []
    a = i
    while a > 0 and beats[a].with_previous:
        a -= 1
    z = i + 1
    while z < len(beats) and beats[z].with_previous:
        z += 1
    return beats[a:z]


def dense(points, step: float = .05) -> np.ndarray:
    """Evenly spaced points along a line, with corners rounded; the ends stay."""
    p = np.asarray(points, float)
    p = p[np.r_[True, np.linalg.norm(np.diff(p, axis=0), axis=1) > 1e-6]]
    if len(p) < 2:
        return p
    for _ in range(2):
        s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]
        q = np.linspace(0, s[-1], max(4, int(s[-1] / step) + 1))
        p = np.c_[np.interp(q, s, p[:, 0]), np.interp(q, s, p[:, 1])]
        m = max(1, min(9, len(p) // 6))
        pad = np.vstack([2 * p[0] - p[m:0:-1], p, 2 * p[-1] - p[-2:-m - 2:-1]])
        k = np.hanning(2 * m + 3)[1:-1]
        p = np.c_[[np.convolve(pad[:, a], k / k.sum(), "valid") for a in (0, 1)]].T
    return p


def length(p) -> float:
    return float(np.linalg.norm(np.diff(np.asarray(p, float), axis=0), axis=1).sum())


def cut(p: np.ndarray, short: float) -> np.ndarray:
    """The path without its last stretch."""
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]
    return p[:max(2, int(np.searchsorted(s, max(.1, s[-1] - short))) + 1)]


def around(p: np.ndarray, things) -> np.ndarray:
    """Bends a path round whatever stands on it: things are (place, room)."""
    p = p.copy()
    for at, room in things:
        d = p - np.asarray(at, float)
        gap = np.linalg.norm(d, axis=1)
        k = int(np.argmin(gap))
        if gap[k] >= room or k in (0, len(p) - 1):
            continue
        way = np.array([-(p[k + 1] - p[k - 1])[1], (p[k + 1] - p[k - 1])[0]])
        way = way / max(1e-9, np.linalg.norm(way))
        way = way * (1 if float(d[k] @ way) >= 0 else -1)
        far = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]
        w = np.exp(-((far - far[k]) / (room * 1.1)) ** 2) * np.clip(far / .4, 0, 1) * np.clip((far[-1] - far) / .4, 0, 1)
        p += w[:, None] * way * (room - float(d[k] @ way))
    return dense(p)


def plan(marks, b, speed) -> Pursuit | None:
    """speed: (character, verb) -> metres per second. None when the target stands still or is not a person."""
    who, lead = b.character, b.target
    if lead not in marks.chars or lead == who:
        return None
    beats = marks.scene.beats
    group = [x for x in together(beats, b) if x.character == lead and x.kind == "action"]
    F, L = np.array(marks.pos[who], float), np.array(marks.pos[lead], float)
    stop = .55 + marks._room(who) + marks._room(lead)
    chars = marks.chars
    vl, vf = speed(chars[lead], "run"), speed(chars[who], "chase")
    if group:
        move = next((x for x in group if x.verb in MOVES), None)
        if move is None:
            return None
        order = [x.id for x in beats]
        if order.index(move.id) < order.index(b.id):              # already on its way
            path = marks.way.get(lead) or [L, L]
        else:
            path = [L, marks.resolve(lead, move.target)]
        path = dense(path)
        if len(path) < 2 or length(path) < .3:
            return None
        T = move.duration or length(path) / speed(chars[lead], move.verb) + .25
        given = None
    else:
        last = next((x for x in reversed(beats[:next((k for k, x in enumerate(beats) if x.id == b.id), 0)]) if x.character == lead and x.kind == "action"), None)
        if last is not None and last.verb in WAITS:
            return None
        s = 1.0 if L[0] >= F[0] else -1.0
        far = float(np.clip(vl * (b.duration or 2.7) * .9, 2.4, 6.5))
        edge = max(STAGE, *(abs(marks.pos[c][0]) for c in chars))
        room = edge - s * L[0]
        pass_by = (marks.dims[who].girth + marks.dims[lead].girth) * 1.15 + .75
        if room >= far:
            path = [L, L + [s * far * .5, -.12], L + [s * far, 0]]
        else:                                                      # no room ahead: round in a curve on the camera's side, and back past the pursuer
            a = max(.8, min(room, far * .38))
            path = [L, L + [s * a * .7, 0], L + [s * a, -pass_by * .5], L + [s * a * .6, -pass_by], L + [-s * max(1.2, far - a), -pass_by]]
        things = [(marks.pos[c], marks._room(c) + marks.dims[lead].girth + .30) for c in chars if c not in (who, lead)]
        things += [(marks.pos[p], q.size + marks.dims[lead].girth + .25) for p, q in marks.props.items() if not marks.holder[p] and q.size >= .16]
        path = around(dense(path), things)
        end = marks.clear(lead, tuple(path[-1]), but=who)
        if math.dist(end, path[-1]) > .02:
            path = dense([*path[:-6], end])
        T = b.duration or length(path) / vl + .25
        given = tuple(map(tuple, np.round(path, 4)))
    trail = cut(dense([F, *path]) if math.dist(F, path[0]) > .05 else path, stop)
    if not b.duration and not (group and group[0].duration):
        T = max(T, length(trail) / vf + .1)
    return Pursuit(lead, given, tuple(map(tuple, np.round(trail, 4))), float(T), float(T + DELAY + .10))


__all__ = ["Pursuit", "plan", "dense", "length", "DELAY"]
