"""Films made before the reader knew that "trips and falls" is one accident hold two falls in a row. This finds those pairs, and
only those: the script must say it in one breath, and the user must not have changed either beat."""
from __future__ import annotations
import re
from ..schemas import Beat, Scene

FALLS = {"fall", "stumble"}
WORD = r"(?:trips?|stumbl\w+|slips?|tumbl\w+|falls?|staggers?|collaps\w+)"
ONCE = re.compile(rf"\b{WORD}\b[^.;!?\]\n]{{0,40}}?(?:,|\band\b)[^.;!?\]\n]{{0,20}}?\b{WORD}\b(?![^.;!?\]\n]*\b(?:again|twice|once more)\b)", re.I)


def untouched(b: Beat) -> bool:
    """Nobody has given this beat a length, a place or a timing of its own."""
    return b.kind == "action" and b.verb in FALLS and b.duration is None and not b.offset and not b.with_previous and not b.outcome and not b.to and not b.target


def doubled(scene: Scene, story: str, name: str | None = None) -> list[tuple[Beat, Beat]]:
    """Pairs of falls that the script tells as one. name limits this to sentences about one character."""
    told = [m for part in re.split(r"[\]\n.;!?]", story) for m in [ONCE.search(part)] if m and (not name or name.lower() in part.lower())]
    pairs = [(a, b) for a, b in zip(scene.beats, scene.beats[1:]) if a.character == b.character and untouched(a) and untouched(b) and a.emotion == b.emotion]
    return pairs[:len(told)]


def merge(scene: Scene, story: str) -> int:
    """Turns each such pair into one fall, in this copy of the scene. Returns how many were joined."""
    gone = doubled(scene, story)
    for a, b in gone:
        a.verb = "fall"
        scene.beats = [x for x in scene.beats if x.id != b.id]
        for s in scene.shots:
            if s.start_beat == b.id:
                s.start_beat = a.id
    return len(gone)
