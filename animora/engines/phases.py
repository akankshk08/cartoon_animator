"""What an audience has to see of an action, and when. Every action that changes something has phases: somebody plants the feet and
strains, the load starts to move, it ends up somewhere else. The times come from the plan that also moves the bodies, objects and
sounds, so they are never guessed from the picture. An action without a rule here is named in the report as not measured."""
from __future__ import annotations
import math
from dataclasses import dataclass
import numpy as np
from .schedule import DUR, HANDOVER, partner

LANDS = {"catch", "bonk", "impact", "bounce"}


@dataclass(frozen=True)
class Phase:
    """One part of an action. needs: what has to be visible in it. detail: a close shot of the touch is enough to prove it.
    pair / body: least height of both people, or of the one who acts, as a share of the picture height. must: without it the
    action is not told."""
    name: str
    t0: float
    t1: float
    needs: tuple[str, ...]
    detail: bool = False
    impact: bool = False
    must: bool = True
    hold: float = 0.0            # seconds it has to stay readable; 0 = a few frames
    pair: float = 0.0
    body: float = .10
    face: float = 0.0
    gives_to: str | None = None  # who must have the object at the end

    def frames(self, fps: float, n: int) -> range:
        if self.impact:
            k, side = round(self.t0 * fps), max(1, round(fps / 24))
            return range(max(0, k - side), min(n, k + side + 1))
        a = min(n - 1, max(0, math.ceil(self.t0 * fps - 1e-6)))
        return range(a, max(a + 1, min(n, math.floor(self.t1 * fps + 1e-6) + 1)))

    def need(self, fps: float, n: int) -> int:
        """Frames in a row that make it readable: four at 24 per second, more for a hold, never more than the phase has."""
        long = len(self.frames(fps, n))
        if self.impact:
            return min(long, max(2, round(fps / 12)))
        return max(1, min(long, max(2, round(fps / 6), round(self.hold * fps))))


def later(bake, x, *who) -> bool:
    """Does the script go on with one of these people after this beat?"""
    i = next(k for k, y in enumerate(bake.timed) if y is x)
    return any(y.beat.character in who and y.beat.kind != "pause" for y in bake.timed[i + 1:])


def turning(x, bake) -> float | None:
    """The moment in which a runner's path has turned halfway, when it turns at all."""
    if not x.way or len(x.way) < 4:
        return None
    p = np.asarray(x.way, float)
    v = np.diff(p, axis=0)
    a = np.unwrap(np.arctan2(v[:, 1], v[:, 0]))
    if np.ptp(a) < math.radians(70):
        return None
    at = p[1 + int(np.argmin(np.abs(a - (a.min() + a.max()) / 2)))]
    k0, k1 = int(x.t0 * bake.fps), min(bake.n, int(x.t1 * bake.fps) + 1)
    root = bake.actors[x.beat.character].joints[k0:k1, 0, :2]
    return (k0 + int(np.argmin(np.linalg.norm(root - at, axis=1)))) / bake.fps


def lands(bake, prop: str, t0: float, t1: float, kind: str) -> float:
    """When something that was let go is caught, or first hits something."""
    hit = [e["t"] for e in bake.events if e["kind"] in LANDS and t0 < e["t"] <= t1 + .5 and e.get("prop") in (None, kind)]
    return min(hit, default=min(t1, t0 + .6))


def of(x, bake, kinds: dict[str, str] | None = None) -> tuple[str | None, str | None, list[Phase]] | None:
    """(partner, object, phases) of a scheduled beat; None when there is no rule for this action."""
    b, v, t0, t1 = x.beat, x.beat.verb, x.t0, x.t1
    T, other = t1 - t0, partner(b, bake.actors)
    kind = (kinds or {}).get(x.prop, "")
    if x.haul and x.prop:
        h = x.haul
        more = min(h.t_end, h.t_move + max(.5, .25 * (h.t_end - h.t_move)))
        return None, x.prop, [Phase("effort", t0 + h.t_grip, t0 + h.t_move, ("actor", "prop", "contact", "face"), True),
                              Phase("first movement", t0 + h.t_move, t0 + more, ("actor", "prop", "contact"), True),
                              Phase("result", t0 + h.t_end - .15, t0 + h.total, ("actor", "prop"))]
    if v == "hug" and other:
        c = next((c for c in bake.contacts if c["beat"] == b.id), None)
        if c is None:
            return None
        k0, k1 = c["k0"] / bake.fps, c["k1"] / bake.fps
        both = ("actor", "partner")
        return other, None, [Phase("approach", k0 - .55, k0 - .04, both),
                             Phase("hold", k0, k1, (*both, "face", "partner_face", "contact"), hold=min(.5, .6 * (k1 - k0)), pair=.30, face=.04),
                             Phase("release", k1 + .12, k1 + .55, both, must=later(bake, x, b.character, other), pair=.24)]
    if v == "give" and x.prop and other and x.land is None:
        a = t0 if b.duration else t1 - DUR["give"]
        out, take, free = (a + q * (t1 - a) for q in HANDOVER)
        return other, x.prop, [Phase("offer", out - .10 * (t1 - a), take, ("actor", "partner", "prop"), pair=.24),
                               Phase("both have it", take, free, ("prop", "contact"), True, pair=.24),
                               Phase("receiver has it", free + .5 * (t1 - free), t1 + .15, ("partner", "prop"), pair=.24, gives_to=other)]
    if v in ("high_five", "punch") and other:
        at = next((e["t"] for e in bake.events if e["kind"] == {"high_five": "clap", "punch": "punch"}[v] and t0 <= e["t"] <= t1), t1 - .55)
        return other, None, [Phase("contact", at, at, ("actor", "partner", "contact"), impact=True)]
    if v == "chase" and other:
        turn = turning(x, bake)
        two = ("actor", "partner")
        return other, None, [Phase("pursuit", t0 + .2 * T, t0 + .5 * T, two, hold=.4), *([Phase("turn", turn - .25, turn + .25, two)] if turn else []), Phase("outcome", t1 - .5, t1, two)]
    if v == "fall":
        up = next((y for y in bake.timed if y.t0 >= t0 and y is not x and y.beat.character == b.character), None)
        return None, None, [Phase("loses balance", t0 + .03, t0 + .24 * T, ("actor",)), Phase("impact", t0 + .30 * T, t0 + .30 * T, ("actor",), impact=True),
                            Phase("recovery", t0 + .74 * T, t1, ("actor",), must=bool(up and up.beat.verb == "stand"))]
    if v == "stumble":
        return None, None, [Phase("loses balance", t0 + .10 * T, t0 + .5 * T, ("actor",)), Phase("catches the balance", t0 + .7 * T, t1, ("actor",))]
    if v in ("toss_up", "throw", "drop", "give") and x.prop:
        rel = t0 + (.15 if v == "drop" else .45)
        end = rel + .95 if v == "toss_up" else lands(bake, x.prop, rel, t1 + 1.5, kind)
        catcher = other if v == "throw" and x.land is None else None
        out = [Phase("release", rel - .12, rel + .06, ("actor", "prop"))]
        if v in ("toss_up", "throw"):
            out.append(Phase("flight", rel + .10, max(rel + .2, end - .10), ("prop",)))
        return catcher, x.prop, [*out, Phase({"catch": "catch", "bonk": "hits the head"}.get(b.outcome, "lands"), end, end, ("partner" if catcher else "actor" if v == "toss_up" else "prop", "prop"), impact=True)]
    if v == "grab" and x.prop:
        at = t0 + .55 * T
        return None, x.prop, [Phase("takes it", at, min(t1, at + .35), ("actor", "prop", "contact"), True)]
    if v == "eat" and x.prop:
        return None, x.prop, [Phase("bites", t0 + .35 * T, t0 + .6 * T, ("actor", "prop"), True)]
    if v == "jump":
        return None, None, [Phase("in the air", t0 + .38 * T, t0 + .66 * T, ("actor",)), Phase("landing", t0 + .74 * T, t0 + .74 * T, ("actor",), impact=True, must=False)]
    if v in ("fly", "climb"):
        return None, None, [Phase("on the way", t0 + .3 * T, t0 + .7 * T, ("actor",))]
    if v == "roar":
        return None, None, [Phase("roar", t0 + .38, min(t1, t0 + .38 + .35 * T), ("actor", "face"))]
    return None


def unsupported(bake) -> list[dict]:
    """Actions of the script that nobody measures, so that silence is never taken for approval."""
    return [{"beat": x.beat.id, "action": x.beat.verb, "who": x.beat.character} for x in bake.timed
            if x.beat.kind == "action" and not x.led and x.beat.character in bake.actors and of(x, bake) is None]
