"""Places where the words and the actions of a script do not match. These are observations about the story, not faults of the
film: nothing is changed, and every repair is an offer that the user accepts or leaves. An offer never contains spoken words."""
from __future__ import annotations
from ..schemas import Beat, Character, Project, Scene
from .accidents import doubled
from .words import ACROSS, TOGETHER, says

MOVES = {"walk", "run", "chase", "sneak", "climb", "fly", "jump"}
OPEN_GROUND = {"meadow", "street", "forest", "beach", "snowfield", "ruins", "school", "room", "cave"}      # sets that people can walk out of; a pond has no way across
HANDS = {"log": 3, "chest": 2, "barrel": 2, "box": 2, "rock": 2}                 # how many can take hold of a thing at once


def said(b: Beat) -> list[str]:
    return [b.text, *b.translations.values()]


def shared(s: Scene, b: Beat, i: int, cast: list[str]) -> tuple[Beat, list[str], int] | None:
    """After a call for everybody: the push or pull that answers it, who could join, and where in the scene they come in."""
    act = next((x for x in s.beats[i + 1:i + 3] if x.kind == "action"), None)
    if act is None or act.verb not in ("push", "pull"):
        return None
    prop = next((q for q in s.props if q.id == act.target), None)
    k = s.beats.index(act)
    with_ = []
    for x in s.beats[k + 1:]:
        if not x.with_previous:
            break
        with_.append(x)
    if prop is None or any(x.verb == act.verb and x.target == act.target for x in with_):      # they already do it together
        return None
    down = {x.character for x in s.beats[max(0, k - 2):k] if x.verb in ("fall", "sit")}       # still on the ground: asked last
    free = sorted((c for c in dict.fromkeys((b.character, *cast)) if c != act.character and c not in {x.character for x in with_}), key=lambda c: c in down)
    return (act, free[:HANDS.get(prop.kind, 2) - 1], k + len(with_)) if free else None


def gaps(p: Project, chars: dict[str, Character]) -> list[dict]:
    """(kind, scene, beat, why, patch) for every gap. patch["shows"] says in plain words what would be added."""
    out = []
    name = lambda c: chars[c].name if c in chars else "Someone"
    listed = lambda who: " and ".join(filter(None, [", ".join(map(name, who[:-1])), name(who[-1])]))
    names = {c: q.name for c, q in chars.items()}
    for n, s in enumerate(p.scenes):
        cast = [c for c in dict.fromkeys(b.character for b in s.beats if b.character) if c in chars]
        for a, b in doubled(s, p.story, {c: names[c] for c in cast}, p.scenes):
            out.append({"kind": "merge", "scene": s, "beat": a, "why": f"The script tells one accident of {name(a.character)}, but the film holds two falls. Join them into one stumble, impact and recovery?",
                        "patch": {"with": b.id, "shows": [f"{name(a.character)} falls once instead of twice"]}})
        for i, b in enumerate(s.beats):
            if b.kind != "line" or not any(says(TOGETHER, t) for t in said(b)):
                continue
            found = shared(s, b, i, cast)
            if found:
                act, crew, last = found
                thing = next(q.kind for q in s.props if q.id == act.target)
                out.append({"kind": "insert_all", "scene": s, "beat": s.beats[last], "why": f"{name(b.character)} calls everybody, but only {name(act.character)} does it. Should {listed(crew)} {act.verb} at the same time?",
                            "patch": {"beats": [Beat(kind="action", character=c, verb=act.verb, target=act.target, to=act.to, emotion="excited", with_previous=True, offset=.25 if k == 0 else .2).model_dump() for k, c in enumerate(crew)],
                                      "shows": [f"{listed([act.character, *crew])} {act.verb} the {thing} together: each takes hold, then it gives way once"]}})
        if n and says(ACROSS, s.title):
            before = p.scenes[n - 1]
            who = [c for c in dict.fromkeys(b.character for b in before.beats if b.character) if c in chars]
            if not before.beats or not who or any(b.kind == "action" and b.verb in MOVES for b in before.beats[-3:]):
                continue
            moved = next((b for b in reversed(before.beats) if b.verb in ("push", "pull") and b.target in {q.id for q in before.props}), None)
            looks = any(b.verb in ("look", "cheer", "point") for b in before.beats[before.beats.index(moved) + 1:]) if moved else True
            if moved and not looks:                              # first of all the audience must see what the work was for
                thing = next(q.kind for q in before.props if q.id == moved.target)
                out.append({"kind": "insert_all", "scene": before, "beat": before.beats[-1], "why": f"\"{s.title}\" shows everybody already there, and nobody has looked at what the {thing} is for. Should the scene before end on it?",
                            "patch": {"beats": [Beat(kind="action", character=c, verb="look", target=moved.target, with_previous=k > 0).model_dump() for k, c in enumerate(who)],
                                      "shows": [f"{listed(who)} look at the {thing} where it came to rest"]}})
            if before.location in OPEN_GROUND:
                out.append({"kind": "insert_all", "scene": before, "beat": before.beats[-1], "why": f"\"{s.title}\" shows everybody already there. Nobody is seen going across. Should they set off together at the end of the scene before?",
                            "patch": {"beats": [Beat(kind="action", character=c, verb="walk", target="2.6,0" if k == 0 else f"{2.6 - .9 * k:.1f},{.25 * (k % 2):.2f}", with_previous=k > 0, offset=.25 if k else 0).model_dump() for k, c in enumerate(who)],
                                      "shows": [f"{listed(who)} walk off to the right, one behind the other"]}})
            elif not moved or looks:
                out.append({"kind": "note", "scene": before, "beat": before.beats[-1], "why": f"Nobody is seen going across before \"{s.title}\". This set has no way across that could be shown, so a crossing would need a scene of its own.", "patch": {}})
    return out
