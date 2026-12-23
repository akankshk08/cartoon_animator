"""Upper-body gestures. Hand targets are (forward, outward, up) from the shoulder, in arm lengths."""
from __future__ import annotations
import math

REST = (.12, .30, -.86)
RESTS = {"human": (.07, .20, -.92), "dinosaur": (.74, .30, -.34), "bird": (-.45, .16, -.50)}


SNAP = {"wave", "point", "gasp", "cheer", "facepalm", "shrug", "roar", "high_five", "hug", "laugh"}      # gestures with a clear pose to arrive at


def env(u: float, a: float = .22, b: float = .25, snap: bool = False) -> float:
    """Ease in, hold, ease out over u in 0..1. With snap: first a small move the other way, then past the pose, then settle into it."""
    def s(x):
        x = min(1, max(0, x))
        return x * x * (3 - 2 * x)
    out = s((1 - u) / b)
    if not snap:
        return min(s(u / a), out)
    ready = -.14 * math.sin(math.pi * min(1, u / (.42 * a)))
    past = .09 * math.sin(math.pi * min(1, max(0, (u - a) / (.75 * a))))
    return min((ready if u < .42 * a else s((u - .42 * a) / (.58 * a))) + past, out)


def gesture(verb: str, u: float, t: float, amp: float = 1.0, side: int = 0, energy: float = 0.0, emotion: str = "neutral") -> dict:
    """Returns hands l/r (or None), weight w, and body offsets for progress u and time t in seconds."""
    w, s = env(u, snap=verb in SNAP), math.sin
    g = {"w": w, "l": None, "r": None, "lean": 0., "side": 0., "drop": 0., "pitch": 0., "yaw": 0., "roll": 0., "twist": 0.}
    if verb == "wave":
        g.update(r=(.22, .55 + .22 * s(t * 15), .72), roll=.10, side=.05)
    elif verb == "point":
        k = 1.05 if u < .3 else 1.0
        g.update(r=(.95 * k, .02, .08), lean=.10, twist=.25)
    elif verb == "shrug":
        g.update(l=(.30, .78, -.12), r=(.30, .78, -.12), roll=.16, drop=-.015, pitch=-.05)
    elif verb == "laugh":
        g.update(l=(.50, -.12, -.52), r=(.50, -.12, -.58), lean=-.14 + .09 * s(t * 24), drop=.03 + .03 * s(t * 24), pitch=-.24 + .08 * s(t * 24))
    elif verb == "gasp":
        g.update(l=(.40, .34, .02), r=(.40, .34, .02), lean=-.20, drop=-.02, pitch=-.08)
    elif verb == "cheer":
        g.update(l=(.12, .42, .86 + .1 * s(t * 14)), r=(.12, .42, .86 - .1 * s(t * 14)), lean=-.08, drop=.04 * abs(s(t * 9)), pitch=-.15)
    elif verb == "facepalm":
        g.update(r=(.52, -.42, .42), pitch=.34, lean=.10)
    elif verb == "nod":
        g.update(pitch=.20 * s(t * 14) * w)
    elif verb == "shake_head":
        g.update(yaw=.36 * s(t * 13) * w)
    elif verb == "dance":
        b = t * 2 * math.pi * 2.0
        g.update(l=(.25, .55, .55 * s(b / 2)), r=(.25, .55, -.55 * s(b / 2)), side=.16 * s(b / 2), drop=.05 + .05 * math.cos(b),
                 roll=-.14 * s(b / 2), twist=.28 * s(b / 2))
    elif verb == "roar":
        k = min(1, u / .24)
        g.update(l=(-.25, .75, -.20), r=(-.25, .75, -.20), lean=-.22 * (1 - k) + .20 * k, pitch=.12 - .34 * k + .05 * s(t * 40), drop=.05 * (1 - k), roll=.04 * s(t * 34))
    elif verb == "punch":
        k = min(1, max(0, (u - .30) / .22))
        back = 1 - k
        g.update(r=(-.45 * back + 1.02 * k, .30 * back, -.05 + .10 * k), l=(.35, .10, .10), lean=-.18 * back + .30 * k, twist=-.55 * back + .50 * k)
    elif verb == "dodge":
        g.update(l=(.30, .60, .15), r=(.30, .60, .15), lean=-.12)
    elif verb == "hug":
        g.update(l=(.82, -.10, .02), r=(.82, -.10, -.12), lean=.16, roll=.16, pitch=-.05)
    elif verb == "high_five":
        k = max(0, 1 - abs(u - .45) / .16)
        g.update(r=(.62 + .22 * k, .05, .80), lean=.08 * k, twist=.20 * k)
    elif verb == "sniff":
        g.update(lean=.34, pitch=.30 + .07 * s(t * 19), drop=.05)
    elif verb == "cry":
        g.update(l=(.50, -.10, .40), r=(.50, -.10, .40), lean=.16 + .03 * s(t * 17), pitch=.30 + .05 * s(t * 17), drop=.03 + .012 * s(t * 17))
    elif verb == "eat":
        g.update(pitch=-.05 + .06 * s(t * 13), lean=.03)
    elif verb == "sneak":
        g.update(l=(.52, .16, -.12 + .06 * s(t * 5)), r=(.52, .16, -.12 - .06 * s(t * 5)))
    elif verb == "stumble":
        g.update(l=(.35, .85, .25 + .55 * s(t * 19)), r=(.35, .85, .25 - .55 * s(t * 19)))
    elif verb == "talk":
        # one hand leads, the other supports; size follows how loud the voice is
        a = (.45 + .55 * energy) * amp
        beat = .5 + .5 * s(t * 4.2 + side)
        lead, rest = (.42 + .14 * beat, .42, -.42 + .42 * a * beat), (.22, .32, -.74 + .10 * a)
        if emotion == "sarcastic":
            lead, rest = (.30, .74, -.18 + .10 * beat), (.02, .42, -.60)
        elif emotion == "sad":
            lead, rest = (.30, .02, -.72), (.30, .02, -.74)
        elif emotion in ("excited", "surprised", "afraid"):
            lead, rest = (.45, .36, -.05 + .36 * a * beat), (.45, .36, .10 - .30 * a * beat)
        elif emotion == "angry":
            lead, rest = (.72, .16, .10 + .20 * beat), (.05, .40, -.62)
        g.update(l=lead if side == 0 else rest, r=rest if side == 0 else lead, pitch=.05 * s(t * 6.3) * a,
                 lean=.05 * a, roll=.045 * s(t * 2.6 + side))
    return g


POSTURE = {   # standing attitude per emotion: lean, head pitch, hip drop
    "sad": (.14, .20, .02), "angry": (.13, .04, .01), "afraid": (-.12, .02, .05), "surprised": (-.10, -.06, -.01),
    "excited": (.04, -.10, -.01), "happy": (-.02, -.04, 0), "sarcastic": (-.07, -.02, .01), "confused": (.05, .04, 0),
    "laughing": (-.1, -.12, .02), "neutral": (0, 0, 0)}
