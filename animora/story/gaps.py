"""Places where the words and the actions of a script do not match. These are observations about the story, not faults of the
film: nothing is changed, and every repair is an offer that the user accepts or leaves."""
from __future__ import annotations
import re
from ..schemas import Beat, Character, Project
from .accidents import doubled

TOGETHER = re.compile(r"\b(everybody|everyone|all together|together|all of us|all of you)\b", re.I)
ACROSS = re.compile(r"\b(other side|far side|across|over there|beyond)\b", re.I)
MOVES = {"walk", "run", "chase", "sneak", "climb", "fly", "jump"}


def gaps(p: Project, chars: dict[str, Character]) -> list[dict]:
    """(kind, scene, beat, why, patch) for every gap."""
    out = []
    name = lambda c: chars[c].name if c in chars else "Someone"
    for n, s in enumerate(p.scenes):
        cast = list(dict.fromkeys(b.character for b in s.beats if b.character))
        for a, b in doubled(s, p.story):
            out.append({"kind": "merge", "scene": s, "beat": a, "why": f"The script tells one accident of {name(a.character)}, but the film holds two falls. Join them into one stumble, impact and recovery?", "patch": {"with": b.id}})
        for i, b in enumerate(s.beats):
            if b.kind != "line" or not TOGETHER.search(b.text):
                continue
            act = next((x for x in s.beats[i + 1:i + 3] if x.kind == "action"), None)
            if act is None or act.verb not in ("push", "pull") or act.target not in {q.id for q in s.props}:
                continue
            i2 = s.beats.index(act)
            after = s.beats[i2 + 1] if i2 + 1 < len(s.beats) else None
            helper = next((c for c in (b.character, *cast) if c != act.character and c in chars), None)
            if helper and not (after and after.kind == "action" and after.verb == act.verb and after.character != act.character):
                out.append({"kind": "insert", "scene": s, "beat": act, "why": f"{name(b.character)} calls everybody, but only {name(act.character)} does it. Should {name(helper)} take a turn as well?",
                            "patch": {"beat": Beat(kind="action", character=helper, verb=act.verb, target=act.target, to=act.to, emotion="excited").model_dump()}})
        if n and ACROSS.search(s.title):
            before = p.scenes[n - 1]
            if before.beats and not any(b.kind == "action" and b.verb in MOVES for b in before.beats[-3:]):
                who = [c for c in dict.fromkeys(b.character for b in before.beats if b.character) if c in chars]
                walk = [Beat(kind="action", character=c, verb="walk", target="right", with_previous=k > 0, offset=round(.25 * k, 2)).model_dump() for k, c in enumerate(who)]
                out.append({"kind": "insert_all", "scene": before, "beat": before.beats[-1], "why": f"\"{s.title}\" shows everybody already there. Nobody is seen going across. Should they set off together at the end of the scene before?", "patch": {"beats": walk}})
    return out
