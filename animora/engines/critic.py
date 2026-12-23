"""Craft indicators: numbers that film editors and animators look at. They point at likely weaknesses; they do not measure beauty or humour."""
from __future__ import annotations
import math
from collections import Counter
import numpy as np
from .skeleton import J, Dims

SINGLE = {"medium", "close_up", "extreme_close_up", "over_shoulder", "reaction"}


def band(x: float, lo: float, hi: float, soft: float) -> float:
    """1 inside [lo, hi], falling to 0 at a distance of `soft`."""
    return max(0.0, 1 - max(lo - x, x - hi, 0) / soft)


def review(built: list[dict], fps: float) -> dict:
    out = {}

    def add(k, score, value, advice=""):
        out[k] = {"score": round(100 * min(1, max(0, score))), "value": value, **({"advice": advice} if score < .6 and advice else {})}
    shots = [(s, i["shot"], (i["b"] - i["a"]) / fps) for s in built for i in s["items"]]
    lens = [q[2] for q in shots]
    beats = [(s, x) for s in built for x in s["bake"].timed]
    if not lens or not beats:
        return {}
    mean = sum(lens) / len(lens)
    add("pace", band(mean, 1.8, 4.6, 4) * .7 + band(max(lens), 0, 9, 8) * .3, f"{mean:.1f} s per shot, longest {max(lens):.1f} s", "Shots are long. Add a reaction or an insert, or split a long line." if mean > 4.6 else "Cuts come very fast. Let some moments breathe.")
    kinds = Counter(q[1].type for q in shots)
    H = -sum(v / len(shots) * math.log(v / len(shots)) for v in kinds.values())
    twice = sum(a[1].type == b[1].type and a[1].subject == b[1].subject and a[0] is b[0] for a, b in zip(shots, shots[1:]))
    add("shot_variety", min(1, H / 1.6) * (1 - .5 * twice / max(1, len(shots) - 1)), f"{len(kinds)} kinds of shot, {twice} repeats", "Many shots look alike. Change the type or the angle of some.")
    speakers = {x.beat.character for _, x in beats if x.beat.kind == "line"}
    single = {q[1].subject for q in shots if q[1].type in SINGLE}
    react = sum(q[1].type == "reaction" for q in shots)
    add("coverage", (len(speakers & single) / max(1, len(speakers))) * .7 + .3 * min(1, react / max(1, len(shots) / 9)), f"{len(speakers & single)} of {len(speakers)} speakers seen close, {react} reaction shots", "Somebody important is never seen close, or nobody is seen reacting.")
    acts = [x.beat for _, x in beats if x.beat.kind == "action"]
    lines = [x.beat for _, x in beats if x.beat.kind == "line"]
    run = best = 0
    for _, x in beats:
        run = run + 1 if x.beat.kind == "line" else 0
        best = max(best, run)
    verbs = Counter(a.verb for a in acts)
    add("action_variety", band(best, 0, 4, 6) * .5 + .5 * min(1, len(verbs) / 6), f"{len(acts)} actions of {len(verbs)} kinds, up to {best} lines without one", "Characters mostly stand and talk. Give them something to do with their bodies.")
    moods = Counter(b.emotion for b in lines)
    add("emotional_range", min(1, len([m for m in moods if m != "neutral"]) / 4) * (1 - .5 * moods.get("neutral", 0) / max(1, len(lines))), f"{len(moods)} moods in {len(lines)} lines", "Most lines are played the same way. Mark the mood in brackets after the name.")
    still = []
    for s in built:
        for c, a in s["bake"].actors.items():
            P, H1 = a.joints, Dims(s["chars"][c]).H
            v = np.linalg.norm(np.diff(P[:, [J["l_hand"], J["r_hand"], J["head"], J["hips"]]], axis=0), axis=2).max(axis=1) * fps / H1
            still.append(float((np.convolve(v, np.ones(int(fps)) / int(fps), "same") < .02).mean()))
    add("life", 1 - 2 * float(np.mean(still)), f"{100 * float(np.mean(still)):.0f}% of the time somebody is almost motionless", "Some characters stand like statues.")
    ten = [t for s in built for t in (s["scene"].plan.tension or [])]
    if len(ten) > 4:
        k = int(np.argmax(ten)) / (len(ten) - 1)
        add("story_shape", band(k, .45, .92, .5) * .6 + .4 * min(1, (max(ten) - ten[-1]) / .25), f"strongest moment at {k:.0%} of the story, ending {'calmer' if ten[-1] < max(ten) else 'at full tension'}", "The strongest moment comes early. Move the biggest trouble towards the end.")
    places = len({(s["scene"].location, s["scene"].time) for s in built})
    total = sum(lens)
    add("change_of_scene", band(total / places, 0, 45, 45), f"{places} settings in {total:.0f} s", "A new place or time of day would refresh the eye.")
    return out


def readiness(errors: list, warnings: list, craft: dict, rights: dict, output, commercial: bool, acted: dict | None = None) -> dict:
    """One answer first, and under it the four separate questions it is made of. None of them replaces a person who watches the film."""
    low = [k for k, v in craft.items() if v["score"] < 50]
    need = []
    if errors:
        need.append(f"{len(errors)} technical fault(s) must be solved")
    lost = [x for x in (acted or {}).get("not_shown", [])]
    if lost:                                                       # named one by one: no average may hide them
        need.append("actions that cannot be seen clearly: " + ", ".join(f"{x['action']} ({', '.join(x['shots']) or x['scene']})" for x in lost))
    if output.height < 1080:
        need.append(f"rendered at {output.height}p; most platforms expect 1080p")
    if commercial and rights["blockers"]:
        need.append("a licence question is open")
    part = lambda bad, items, good="passed", what="failed": {"state": what if bad else good, "items": items}
    parts = {"technical": part(errors, [{"text": e["detail"], "shot": e["where"], "t": e.get("facts", {}).get("t")} for e in errors if "detail" in e]),
             "actions": part(lost, missing(lost)),
             "rights": part(commercial and rights["blockers"], [{"text": str(b)} for b in rights["blockers"]] if commercial else []),
             "delivery": part(output.height < 1080, [{"text": f"{output.height}p is a preview size; most platforms expect 1080p"}] if output.height < 1080 else [], what="preview only"),
             "person": {"state": "open", "items": [{"text": "a person watches the whole film with sound"}]}}
    return {"technical": "passed" if not errors else "failed", "technical_warnings": len(warnings), "craft_score": round(sum(v["score"] for v in craft.values()) / max(1, len(craft))), "weak_points": low, "missing_actions": len(lost),
            "not_measured": sorted({x["action"] for x in (acted or {}).get("not_measured", [])}),
            "verdict": {"state": "not ready" if need else "waiting for a person", "parts": parts},
            "publication": "not ready" if need else "ready for a person to watch and approve", "still_needed": need + ["a person watches the whole film with sound"]}


def missing(lost: list[dict]) -> list[dict]:
    """One note for every phase that cannot be seen: what, in which shot, at which second, and a picture from the film."""
    from .staging import tell
    return [{"text": f"{x.get('name', x.get('who', 'Somebody'))}, {x['action'].replace('_', ' ')}, {ph['phase']}: {tell([ph])}", "shot": ph.get("shot"), "t": ph.get("seconds"), "still": ph.get("still")}
            for x in lost for ph in x.get("phases", []) if ph.get("must", True) and not ph["shown"]]
