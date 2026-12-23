"""Films made before the reader knew that "trips and falls" is one accident hold two falls in a row. This finds those pairs, and
only those: the script is read again, and scene by scene and character by character every fall in the film must match a place in the
text. Where the match is not certain, nothing is offered."""
from __future__ import annotations
from ..schemas import Beat, Scene
from .screenplay import MISHAPS, parse


def untouched(b: Beat) -> bool:
    """Nobody has given this beat a length, a place or a timing of its own."""
    return b.kind == "action" and b.verb in MISHAPS and b.duration is None and not b.offset and not b.with_previous and not b.outcome and not b.to and not b.target


def written(scene: Scene, story: str, names: list[str], scenes: list[Scene] | None) -> dict | None:
    """The part of the script this scene was built from: by its title, or by its place when the film still has as many scenes as the text."""
    drafts = parse(story, names).scenes
    same = [d for d in drafts if d["title"] == scene.title]
    if len(same) == 1:
        return same[0]
    if scenes and len(scenes) == len(drafts):
        return next((d for s, d in zip(scenes, drafts) if s.id == scene.id), None)
    return drafts[0] if len(drafts) == 1 and not scenes else None


def matches(told: list[list[str]], have: list[Beat]) -> list[list[tuple[Beat, Beat]]]:
    """Every way in which the falls in the film can be the falls in the text. An accident told with two words may stand in the film as two beats or as one."""
    if not told:
        return [] if have else [[]]
    out, g = [], told[0]
    if len(have) >= len(g) > 1 and have[len(g) - 1].verb == g[-1]:      # older versions named the first word differently
        pair = [(have[0], have[1])] if len(g) == 2 else []
        out += [pair + r for r in matches(told[1:], have[len(g):])]
    if have and (have[0].verb == ("fall" if "fall" in g else g[0])):
        out += matches(told[1:], have[1:])
    return out


def doubled(scene: Scene, story: str, names: dict[str, str] | None = None, scenes: list[Scene] | None = None) -> list[tuple[Beat, Beat]]:
    """Pairs of falls that the script tells as one accident. names: character id -> name in the script."""
    names = names or {b.character: b.character for b in scene.beats if b.character}
    if sum(b.kind == "action" and b.verb in MISHAPS for b in scene.beats) < 2:
        return []
    text = written(scene, story, list(names.values()), scenes)
    out = []
    for c, name in names.items() if text else ():
        told = [b["told"] for b in text["beats"] if b["kind"] == "action" and b["who"].lower() == name.lower() and set(b["told"]) <= MISHAPS]
        ways = matches(told, [b for b in scene.beats if b.kind == "action" and b.character == c and b.verb in MISHAPS])
        if len(ways) == 1:                                       # two possible readings are none
            out += ways[0]
    at = {b.id: k for k, b in enumerate(scene.beats)}
    return sorted(((a, b) for a, b in out if at[b.id] == at[a.id] + 1 and untouched(a) and untouched(b) and a.emotion == b.emotion), key=lambda q: at[q[0].id])


def join(scene: Scene, a: Beat, b: Beat) -> None:
    """One fall in place of two. A shot that began on the second begins on the first; the user's shots stay."""
    a.verb = "fall"
    scene.beats = [x for x in scene.beats if x.id != b.id]
    for s in scene.shots:
        if s.start_beat == b.id:
            s.start_beat, s.at = a.id, min(.95, round(.5 + s.at / 2, 3))      # still in the second half of the accident


def merge(scene: Scene, story: str, names: dict[str, str] | None = None, scenes: list[Scene] | None = None) -> int:
    """Turns each such pair into one fall, in this copy of the scene. Returns how many were joined."""
    gone = doubled(scene, story, names, scenes)
    for a, b in gone:
        join(scene, a, b)
    return len(gone)
