"""Assisted mode: concrete suggestions that change nothing until the user accepts them."""
from __future__ import annotations
import re
from ..schemas import Beat, Character, Project, new_id
from .accidents import join
from .gaps import gaps

LOUD = {"fall", "toss_up", "throw", "jump"}


def suggest(p: Project, chars: dict[str, Character]) -> list[dict]:
    out = []

    def add(kind, sc, at_beat, why, **patch):
        out.append({"id": new_id("sg"), "kind": kind, "scene": sc.id, "beat": at_beat.id if at_beat else None, "why": why, "patch": patch})
    for g in gaps(p, chars):
        add(g["kind"], g["scene"], g["beat"], g["why"], **g["patch"])
    for s in p.scenes:
        who = list(dict.fromkeys(b.character for b in s.beats if b.character))
        for i, b in enumerate(s.beats):
            nxt = s.beats[i + 1] if i + 1 < len(s.beats) else None
            name = chars[b.character].name if b.character in chars else "Someone"
            if b.kind == "line":
                want = mood(b.text)
                if b.emotion == "neutral" and want:
                    add("emotion", s, b, f"\"{b.text[:60]}\" reads as {want}. The voice and face would follow.", emotion=want)
                if len(b.text) > 110 and not p.dialogue_locked:
                    cut = max((m.end() for m in re.finditer(r"[.!?,।]\s", b.text[:100])), default=0)
                    if cut > 20:
                        add("split", s, b, f"{name} speaks for a long time. Splitting the line lets the camera and the other character react.", at=cut)
                if re.search(r"\d", b.text) and not p.dialogue_locked:
                    add("note", s, b, "Spell out the number so the voice reads it correctly.")
            elif b.verb in LOUD and len(who) > 1 and not (nxt and (nxt.with_previous or nxt.verb in ("gasp", "laugh"))):
                o = next(w for w in who if w != b.character)
                add("insert", s, b, f"Nobody reacts when {name} does this. A reaction sells the joke.", beat=Beat(kind="action", character=o, verb="gasp", emotion="surprised", with_previous=True, offset=.5).model_dump())
        if s.beats and all(b.kind == "line" for b in s.beats[:3]):
            b0 = s.beats[0]
            add("insert_first", s, b0, "The scene opens on talking heads. An entrance shows where we are.", beat=Beat(kind="action", character=b0.character, verb="wave", emotion="happy").model_dump())
        if s is p.scenes[-1] and s.beats and s.beats[-1].kind == "line":
            add("insert", s, s.beats[-1], "Films end better on a picture than on a word.", beat=Beat(kind="action", character=s.beats[-1].character, verb="laugh", emotion="laughing").model_dump())
        if len(s.beats) > 40:
            add("note", s, None, "This scene is long. Two shorter scenes render and re-render faster.")
    return out[:40]


def mood(t: str) -> str | None:
    low = t.lower()
    for e, rx in (("laughing", r"\b(ha ?ha|hee ?hee|lol)"), ("sad", r"\b(sorry|miss you|alone|goodbye|lost)\b"), ("afraid", r"\b(help|scared|run!|ghost|monster)\b"), ("angry", r"\b(stop it|enough|how dare|hate)\b"),
                  ("surprised", r"\b(what\?!|oh no|no way|wow)|\?!"), ("confused", r"\b(huh|i don't understand|what do you mean)\b"), ("happy", r"\b(thank you|love|great|yay|wonderful)\b")):
        if re.search(rx, low):
            return e
    return "excited" if t.count("!") >= 1 else None


def apply(p: Project, s: dict) -> Project:
    """Returns a changed copy. Raises ValueError when the suggestion no longer fits the script."""
    p = p.model_copy(deep=True)
    scene = next((x for x in p.scenes if x.id == s["scene"]), None)
    k = next((i for i, b in enumerate(scene.beats) if b.id == s["beat"]), None) if scene else None
    if k is None:
        raise ValueError("That part of the script has changed, so the suggestion no longer fits.")
    b, q = scene.beats[k], s["patch"]
    if s["kind"] == "emotion":
        b.emotion = q["emotion"]
    elif s["kind"] in ("insert", "insert_first"):
        scene.beats.insert(k + (s["kind"] == "insert"), Beat.model_validate(q["beat"]))
        for sh in scene.shots if s["kind"] == "insert_first" else ():      # the user's opening shot opens on the new beginning
            if sh.start_beat == b.id and not sh.at:
                sh.start_beat = scene.beats[k].id
    elif s["kind"] == "insert_all":
        scene.beats[k + 1:k + 1] = [Beat.model_validate(x) for x in q["beats"]]
    elif s["kind"] == "merge":
        if k + 1 >= len(scene.beats) or scene.beats[k + 1].id != q["with"]:
            raise ValueError("That part of the script has changed, so the suggestion no longer fits.")
        join(scene, b, scene.beats[k + 1])
    elif s["kind"] == "split":
        if p.dialogue_locked:
            raise ValueError("Dialogue is locked. Unlock it to accept changes to spoken lines.")
        first, rest = b.text[:q["at"]].strip(), b.text[q["at"]:].strip()
        if not first or not rest:
            raise ValueError("That line has changed, so the suggestion no longer fits.")
        b.text = first
        scene.beats.insert(k + 1, Beat(kind="line", character=b.character, text=rest, emotion=b.emotion))
    else:
        raise ValueError("This is advice, so there is nothing to apply automatically.")
    return Project.model_validate(p.model_dump())
